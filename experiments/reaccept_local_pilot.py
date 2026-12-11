"""Run upstream REACCEPT updater with explicitly substituted local services.

This is a local-adapted variant: MiniLM cosine retrieval over a filtered corpus,
Ollama Qwen3, and CommitUp's shared Maven validator. It is not the original
OpenAI-embedding/GPT configuration. Upstream updater and prompt text are loaded
from the pinned checkout; the original updater permits up to eight iterations.
"""
import argparse
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import types
import uuid

import numpy as np
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
from components import set_test_environment
from core.console import BoxedconsoleConfigs, get_boxed_console
from core.llms.llm_factory import LLMConfig, LLMFactory, SupportLLM
from data.load_data import load_data


def load_upstream_prompts(path):
    """Read literal prompt templates from the upstream source, without LangChain."""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'Prompt')
    found = {}
    for node in cls.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name.startswith('human_template_') and isinstance(node.value, ast.Call):
                found[name] = ast.literal_eval(node.value.args[0])
            elif name == 'system_message':
                found[name] = ast.literal_eval(node.value.keywords[0].value)
    required = {'system_message', 'human_template_diff_sample', 'human_template_compile', 'human_template_unit_test', 'human_template_cover_test'}
    if not required <= found.keys():
        raise ValueError('Upstream prompt structure changed')
    return found


class Template:
    def __init__(self, template):
        self.template = template

    def format(self, **kwargs):
        return types.SimpleNamespace(content=self.template.format(**kwargs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', required=True, type=int)
    parser.add_argument('--upstream', type=Path, default=Path('/tmp/semalign-reaccept/update'))
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--vectors', type=Path, required=True)
    parser.add_argument('--embedding-model', type=Path, required=True)
    args = parser.parse_args()
    cases = load_data()
    if not 0 <= args.index < len(cases):
        parser.error('index outside benchmark')
    case = cases[args.index]
    out = ROOT / 'run_logs' / f'reaccept-local__{uuid.uuid4()}' / f"{args.index}__{case['instance_id']}"
    out.mkdir(parents=True)
    BoxedconsoleConfigs.out_dir = out
    result = {'case_id': case['instance_id'], 'method': 'REACCEPT-local-adapted',
              'model': 'qwen3:latest', 'embedding_model': str(args.embedding_model),
              'database_sha256': hashlib.sha256(args.database.read_bytes()).hexdigest(),
              'upstream_updater_sha256': hashlib.sha256((args.upstream / 'util/updater.py').read_bytes()).hexdigest(),
              'max_upstream_iterations': 8, 'status': 'started', 'attempts': []}
    started = time.monotonic()
    try:
        rows = json.loads(args.database.read_text(encoding='utf-8'))
        vectors = np.load(args.vectors, allow_pickle=False)
        if len(rows) != len(vectors):
            raise ValueError('Embedding count differs from database')
        old = case['product_info']['old_code']; new = case['product_info']['new_code']
        query = ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), fromfile='old', tofile='new'))
        model = SentenceTransformer(str(args.embedding_model), device='cpu', local_files_only=True)
        q = model.encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]
        idx = int(np.argmax(vectors @ q))
        selected = rows[idx]
        result['retrieved'] = {'index': idx, 'similarity': float(vectors[idx] @ q), **selected}

        prompts = load_upstream_prompts(args.upstream / 'util/llm/prompt.py')
        prompt_class = type('Prompt', (), {name: Template(value) for name, value in prompts.items() if name.startswith('human_template_')})
        llm = LLMFactory.create(LLMConfig(SupportLLM.Qwen3_ollama, temperature=0, debug_mode=True))
        llm.append_system_message(prompts['system_message'])

        class Conversation:
            def predict(self, *, input):
                llm.append_user_message(input)
                return llm.query()

        class Knowledge:
            @classmethod
            def retrieve(cls, diff):
                return types.SimpleNamespace(diff_product=selected['product_diff'], diff_test=selected['test_diff'])

        for name, attr, value in [('util.llm.chain', 'Chain', types.SimpleNamespace(conversation=Conversation())),
                                  ('util.llm.prompt', 'Prompt', prompt_class),
                                  ('util.react.knowledge', 'KnowledgeBase', Knowledge)]:
            module = types.ModuleType(name); setattr(module, attr, value); sys.modules[name] = module
        sys.path.insert(0, str(args.upstream.resolve()))
        from util.updater import Updater
        Updater.output_path = str(out)

        env = set_test_environment(case, get_boxed_console(debug_mode=True))
        env.switch(); env.configure()
        state, description, message = env.get_init_test_res()
        if state != 3:
            raise RuntimeError(f'Initial validation failed: {state} {description} {message}')
        test_path = Path(env.environment) / env.project / env.source_class_test
        if test_path.read_text(encoding='utf-8').count(case['test_info']['new_code']) != 1:
            raise RuntimeError('Cannot safely replace reference test')
        env.update_test(case['test_info']['old_code'])

        class Validator:
            coverage = env.coverage

            def update_method(self, last, generated):
                text = test_path.read_text(encoding='utf-8')
                if text.count(last) != 1:
                    raise RuntimeError('Cannot safely replace previous candidate')
                test_path.write_text(text.replace(last, generated, 1), encoding='utf-8')

            def test(self):
                state, desc, message = env.test()
                result['attempts'].append({'state': state, 'description': desc, 'message': str(message),
                                           'class_line_coverage': env.generate_coverage})
                return state, desc, str(message)

        source = types.SimpleNamespace(project=case['repo'], commit=case['commit'], number=str(args.index),
                                       old_product=old, new_product=new, old_test=case['test_info']['old_code'],
                                       new_test=case['test_info']['new_code'])
        diff = types.SimpleNamespace(diff_product=query, diff_test='')
        candidate = Updater.update(source, diff, Validator())
        result.update(status='finished', candidate=candidate)
    except Exception as exc:
        result.update(status='error', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        result['elapsed_seconds'] = round(time.monotonic() - started, 3)
        (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print('Result:', out / 'result.json')


if __name__ == '__main__':
    main()

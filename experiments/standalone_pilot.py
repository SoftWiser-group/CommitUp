"""One-shot LLM-Standalone pilot on an isolated CommitUp benchmark checkout.

The developer test is used only by the validation environment to replace the
target method; it is not included in the model prompt.
"""
import argparse
import json
from pathlib import Path
import time
import uuid

from dotenv import load_dotenv
load_dotenv()

from components import set_test_environment
from core.console import BoxedconsoleConfigs, get_boxed_console
from core.llms.llm_factory import LLMConfig, LLMFactory, SupportLLM
from data.load_data import load_data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index', type=int, required=True)
    args = parser.parse_args()
    cases = load_data()
    if not 0 <= args.index < len(cases):
        parser.error('index outside benchmark')
    case = cases[args.index]
    out = Path(__file__).resolve().parents[1] / 'run_logs' / f'standalone__{uuid.uuid4()}' / f"{args.index}__{case['instance_id']}"
    out.mkdir(parents=True)
    BoxedconsoleConfigs.out_dir = out
    console = get_boxed_console(debug_mode=True)
    result = {'case_id': case['instance_id'], 'method': 'llm-standalone', 'model': 'qwen3:latest', 'status': 'started'}
    started = time.monotonic()
    try:
        env = set_test_environment(case, console)
        env.switch()
        env.configure()
        state, description, message = env.get_init_test_res()
        result['initial_state'] = state
        result['initial_coverage'] = env.coverage
        if state != 3:
            raise RuntimeError(f'Initial validation failed: {state} {description} {message}')
        llm = LLMFactory.create(LLMConfig(SupportLLM.Qwen3_ollama, temperature=0, debug_mode=True))
        prompt = ('Update the old Java unit test to work with the new production code. '
                  'Preserve its testing intent. Return only the updated test method in a java code block.\n'
                  f'OLD PRODUCTION CODE:\n{case["product_info"]["old_code"]}\n'
                  f'NEW PRODUCTION CODE:\n{case["product_info"]["new_code"]}\n'
                  f'OLD TEST:\n{case["test_info"]["old_code"]}')
        llm.append_user_message(prompt)
        raw = llm.query()
        candidate, error = llm.parse_java_response(raw)
        result['raw_response'] = raw
        result['candidate'] = candidate
        if candidate is None:
            result.update(status='invalid_response', error=error)
            return
        test_path = Path(env.environment) / env.project / env.source_class_test
        original = test_path.read_text(encoding='utf-8')
        if original.count(case['test_info']['new_code']) != 1:
            raise RuntimeError('Expected developer test was not found exactly once; cannot validate safely')
        env.update_test(candidate)
        state, description, message = env.test()
        result.update(status='validated', state=state, description=description,
                      message=str(message), class_line_coverage=env.generate_coverage)
    except Exception as exc:
        result.update(status='error', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        result['elapsed_seconds'] = round(time.monotonic() - started, 3)
        (out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
        print('Result:', out / 'result.json')


if __name__ == '__main__':
    main()

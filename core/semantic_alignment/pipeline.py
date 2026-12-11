"""Experimental semantic planning and evidence-aware candidate checking."""
import json
import re
from copy import deepcopy

import javalang

from core.semantic_alignment.models import AlignmentArtifact


class EvidenceMismatch(ValueError):
    """A plan citation does not occur in its declared input source."""

    def __init__(self, location, source, text, matches):
        self.location = location
        self.source = source
        self.text = text
        self.matches = matches
        super().__init__(f'{location}: evidence {source}: {text!r} does not match the named input')


class SemanticPlanError(ValueError):
    """The model did not produce a valid plan within the allowed attempts."""


def _compact(text):
    return re.sub(r'\s+', '', text)


def _retry_feedback(exc, old_test, old_product, new_product, context):
    """Give actionable source-specific feedback without fabricating citations."""
    feedback = f'Invalid plan: {exc}. '
    if isinstance(exc, EvidenceMismatch):
        matches = ', '.join(exc.matches) if exc.matches else 'none'
        feedback += (
            f'The exact text appears in these input sources (ignoring whitespace): {matches}. '
            'Use the correct source only when it supports the claim; a context or old_test '
            'citation cannot replace the required production_diff evidence for modify, add or delete. '
            'Do not invent or relabel evidence merely to pass validation.\n'
            'The following are excerpts of the actual allowed inputs. Copy an exact substring '
            'from the appropriate source, or choose uncertain when the claim is unsupported.\n'
        )
        for name, value in [('OLD TEST (old_test)', old_test),
                            ('OLD PRODUCTION (production_diff)', old_product),
                            ('NEW PRODUCTION (production_diff)', new_product),
                            ('TEST SETUP AND NEW CLASS CONTEXT (context)', context)]:
            excerpt = value[:4000]
            feedback += f'\n{name}:\n{excerpt}'
            if len(value) > len(excerpt):
                feedback += '\n[excerpt truncated; see the original input for the rest]'
    else:
        feedback += 'Correct the JSON using exact input evidence. '
    return (feedback + '\nIf an add decision has no direct production-change evidence, remove it instead of '
            'inventing evidence. If a delete decision lacks evidence, change it to uncertain. '
            'Retain exactly one decision per old semantic. Return the complete corrected JSON.')


def _assertions(code):
    """Identify common JUnit assertions in a Java method; unknown syntax fails closed."""
    tree = javalang.parse.parse('class Wrapper { ' + code + ' }')
    calls = []
    for _, node in tree.filter(javalang.tree.MethodInvocation):
        if node.member.startswith('assert') or node.member in {'fail', 'verify'}:
            calls.append(node.member)
    return calls


def normalize_plan_format(response, old_test, old_product, new_product, context):
    """Repair missing record IDs and unambiguous evidence labels, not semantics."""
    response = deepcopy(response)
    if not isinstance(response, dict):
        return response
    decisions = response.get('decisions')
    if isinstance(decisions, list):
        used = {d.get('id') for d in decisions if isinstance(d, dict) and isinstance(d.get('id'), str)}
        for index, decision in enumerate(decisions, 1):
            if isinstance(decision, dict) and not decision.get('id'):
                identifier = f'auto_decision_{index}'
                while identifier in used:
                    identifier += '_'
                decision['id'] = identifier
                used.add(identifier)
    sources = {'old_test': old_test, 'production_diff': old_product + '\n' + new_product, 'context': context}
    for group in ('old_semantics', 'changes', 'decisions'):
        items = response.get(group)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get('evidence'), list):
                continue
            for evidence in item['evidence']:
                if not isinstance(evidence, dict) or not isinstance(evidence.get('text'), str):
                    continue
                text = re.sub(r'\s+', '', evidence['text'])
                if not text:
                    continue
                matches = [name for name, source in sources.items() if text in re.sub(r'\s+', '', source)]
                if evidence.get('source') not in matches and len(matches) == 1:
                    evidence['source'] = matches[0]
    return response


def validate_itemized_plan(artifact, old_test, old_product, new_product, context=''):
    """Check traceability and itemization, not whether the model's interpretation is true."""
    if not artifact.old_semantics or not artifact.changes or not artifact.decisions:
        raise ValueError('all three lists must be nonempty')
    references = []
    for unit in artifact.old_semantics:
        if not any(e.source == 'old_test' for e in unit.evidence):
            raise ValueError(f'old semantic {unit.id} needs old_test evidence')
    for decision in artifact.decisions:
        if decision.action.value != 'add':
            if len(decision.old_semantic_ids) != 1:
                raise ValueError(f'decision {decision.id} must reference exactly one old semantic')
            references.extend(decision.old_semantic_ids)
        if decision.action.value in {'modify', 'add', 'delete'} and not any(
                e.source == 'production_diff' for e in decision.evidence):
            raise ValueError(f'{decision.action.value} decision {decision.id} needs production_diff evidence')
    expected = {unit.id for unit in artifact.old_semantics}
    if set(references) != expected or len(references) != len(expected):
        raise ValueError('each old semantic must have exactly one non-add decision')
    sources = {'old_test': old_test, 'production_diff': old_product + '\n' + new_product, 'context': context}
    for group in ('old_semantics', 'changes', 'decisions'):
        for index, item in enumerate(getattr(artifact, group)):
            for evidence_index, evidence in enumerate(item.evidence):
                text = _compact(evidence.text)
                matches = [name for name, value in sources.items() if text and text in _compact(value)]
                if evidence.source not in matches:
                    location = f'{group}[{index}].evidence[{evidence_index}]'
                    raise EvidenceMismatch(location, evidence.source, evidence.text, matches)


def create_plan(case, llm, *, test_setup='', production_context=''):
    old_test = case['test_info']['old_code']
    old_product = case['product_info']['old_code']
    new_product = case['product_info']['new_code']
    context = test_setup + '\n' + production_context
    prompt = f'''Identify distinct test semantics in the old Java test, then align each one to the production change.
Each old semantic is one meaningful test obligation: describe its scenario, action and expected observation.
Use as many or as few semantics as needed; do not invent obligations unsupported by the old test.
For EACH old semantic choose exactly one decision: preserve, modify, delete, or uncertain.
Every such decision MUST reference exactly one old semantic ID, and each ID must appear exactly once.
Use preserve when the old obligation remains valid; modify when a change requires a different obligation;
use uncertain when the available evidence is insufficient. Delete only with direct change evidence.
Analyze the existing test scenario under its setup, including the initial state; do not assume an existing
criterion or other setup that is not shown. Preserve the old test's observable behavior for that scenario.
Do not replace it with a broader new scenario. If the change might require an additional scenario, distinguish
it from the existing obligation, and use uncertain if the supplied code does not establish its behavior.
Separately add an add decision (with no old semantic IDs) only for a new obligation supported by the change.
For modify, add and delete decisions include production_diff evidence. For each old semantic include old_test evidence.
Return a JSON object with keys
old_semantics, changes, decisions. Each old_semantics item has id, scenario, action,
expectation, evidence (list of {{source: "old_test", text: exact substring}}).
Each changes item has description, evidence (list of {{source: "production_diff", text: exact substring of old or new production code}}), uncertainty (string or null).
Each decisions item has id, action (preserve, modify, add, delete, or uncertain),
old_semantic_ids (list), target_semantics, rationale, evidence (same structure).
Evidence may also cite {{source: "context", text: exact substring from TEST SETUP or NEW CLASS CONTEXT}}.
The target_semantics of each decision must state what the updated test should check or why the item is uncertain.
For each evidence text copy a SHORT, uninterrupted, exact substring from the input,
such as a single method name or class name, without parentheses, quotes, or punctuation.
For example, use "assertTrue" instead of copying a whole assertion. Do not paraphrase or complete expressions.
production_diff evidence must occur in OLD PRODUCTION or NEW PRODUCTION, not merely in the old test or context.
The same text can occur in multiple sources; cite the source that actually supports the claim.
Do not copy entire multi-line statements. Escape all quotes inside JSON strings.
Do not use the developer's updated test. Return JSON only.
OLD TEST:\n{old_test}\nTEST SETUP:\n{test_setup}\nOLD PRODUCTION:\n{old_product}\nNEW PRODUCTION:\n{new_product}\nNEW CLASS CONTEXT:\n{production_context}'''
    llm.clear_history()
    llm.append_user_message(prompt)
    for _ in range(3):
        response, error = llm.parse_json_response(llm.query())
        try:
            if response is None:
                raise ValueError(error)
            response = normalize_plan_format(response, old_test, old_product, new_product, context)
            artifact = AlignmentArtifact.model_validate({'case_id': case['instance_id'], **response})
            validate_itemized_plan(artifact, old_test, old_product, new_product, context)
            return artifact
        except (ValueError, TypeError) as exc:
            llm.append_user_message(_retry_feedback(exc, old_test, old_product, new_product, context))
    raise SemanticPlanError('Could not obtain a valid semantic alignment plan after three attempts')


def candidate_issue(old_test, candidate):
    """Conservative structural check, not a proof of semantic preservation."""
    if isinstance(candidate, str) and re.search(r'^\s*import\s+', candidate, re.MULTILINE):
        return ('Return only the complete test method; do not include import declarations. '
                'Use the existing test class imports or fully qualified names when needed.')
    try:
        old = _assertions(old_test)
        new = _assertions(candidate)
    except (javalang.parser.JavaSyntaxError, javalang.tokenizer.LexerError, TypeError):
        return 'Could not parse the candidate Java method; return valid Java.'
    if old and not new:
        return 'The old test contains assertions, but the candidate has none. Restore the test oracle; do not remove assertions to fix compilation.'
    return None


def guidance(plan):
    return ('\nItemized semantic alignment plan: address each preserve and modify decision in the '
            'updated test, and include each evidence-supported add decision. Do not silently treat '
            'uncertain decisions as confirmed or remove assertions merely to fix compilation. '
            'Follow the supplied evidence and preserve the test intent. When combining obligations, '
            'consider operation order, shared state, setup and cleanup; avoid allowing one scenario '
            'to change another scenario\'s preconditions. Do not infer the resulting '
            'object type solely from a combining operation; an empty initial state may simplify the result.\n' +
            json.dumps(plan.model_dump(mode='json', exclude={'assessments', 'execution'}), ensure_ascii=False, indent=2))

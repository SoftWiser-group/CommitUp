import unittest
from copy import deepcopy
from core.semantic_alignment.pipeline import candidate_issue, validate_itemized_plan, guidance, normalize_plan_format, create_plan
from core.semantic_alignment.models import AlignmentArtifact
from main import semantic_plan_failure_info


class GuardTest(unittest.TestCase):
    def test_dropped_assertion_rejected(self):
        old = '@Test public void testA() { assertTrue(foo()); }'
        self.assertIsNotNone(candidate_issue(old, '@Test public void testA() { foo(); }'))

    def test_assertion_in_comment_does_not_satisfy_guard(self):
        old = '@Test public void testA() { assertTrue(foo()); }'
        self.assertIsNotNone(candidate_issue(old, '@Test public void testA() { /* assertTrue(foo()); */ foo(); }'))

    def test_changed_assertion_accepted(self):
        old = '@Test public void testA() { assertTrue(foo()); }'
        self.assertIsNone(candidate_issue(old, '@Test public void testA() { assertEquals(1, foo()); }'))

    def test_invalid_candidate_rejected(self):
        self.assertIsNotNone(candidate_issue('@Test public void testA() { assertTrue(foo()); }', 'broken'))

    def test_import_in_candidate_produces_actionable_error(self):
        issue = candidate_issue('@Test public void t(){ assertTrue(foo()); }',
                                'import org.junit.Assert;\n@Test public void t(){ Assert.assertTrue(foo()); }')
        self.assertIn('do not include import', issue)


class ItemizedAlignmentTest(unittest.TestCase):
    def plan(self):
        evidence = lambda source, text: {'source': source, 'text': text}
        return {'case_id': 'case',
                'old_semantics': [
                    {'id': 's1', 'scenario': 'query', 'action': 'call old', 'expectation': 'query made', 'evidence': [evidence('old_test', 'old')]},
                    {'id': 's2', 'scenario': 'query', 'action': 'observe', 'expectation': 'true', 'evidence': [evidence('old_test', 'assertTrue')]},
                ],
                'changes': [{'description': 'changed', 'evidence': [evidence('production_diff', 'new')]}],
                'decisions': [
                    {'id': 'd1', 'action': 'preserve', 'old_semantic_ids': ['s1'], 'target_semantics': 'call', 'rationale': 'unchanged', 'evidence': [evidence('old_test', 'old')]},
                    {'id': 'd2', 'action': 'modify', 'old_semantic_ids': ['s2'], 'target_semantics': 'observe new', 'rationale': 'changed', 'evidence': [evidence('production_diff', 'new')]},
                    {'id': 'd3', 'action': 'add', 'old_semantic_ids': [], 'target_semantics': 'check boundary', 'rationale': 'changed', 'evidence': [evidence('production_diff', 'new')]},
                ]}

    def validate(self, data):
        artifact = AlignmentArtifact.model_validate(data)
        validate_itemized_plan(artifact, 'assertTrue(old())', 'old', 'new')
        return artifact

    def test_multiple_semantics_and_new_obligation(self):
        plan = self.validate(self.plan())
        self.assertIn('"s1"', guidance(plan))
        self.assertIn('"s2"', guidance(plan))
        self.assertIn('"add"', guidance(plan))

    def test_missing_or_duplicate_decision_is_rejected(self):
        data = self.plan()
        data['decisions'].pop(1)
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            self.validate(data)
        data = self.plan()
        data['decisions'][1]['old_semantic_ids'] = ['s1']
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            self.validate(data)

    def test_addition_requires_change_evidence(self):
        data = self.plan()
        data['decisions'][2]['evidence'] = [{'source': 'old_test', 'text': 'old'}]
        with self.assertRaisesRegex(ValueError, 'production_diff'):
            self.validate(data)

    def test_repairs_missing_identifier_and_unique_source_label_only(self):
        data = self.plan()
        del data['decisions'][2]['id']
        data['decisions'][1]['evidence'].append({'source': 'production_diff', 'text': 'getter'})
        repaired = normalize_plan_format(data, 'assertTrue(old())', 'old', 'new', 'public getter')
        self.assertEqual('auto_decision_3', repaired['decisions'][2]['id'])
        self.assertEqual('context', repaired['decisions'][1]['evidence'][-1]['source'])
        self.assertNotIn('id', data['decisions'][2])
        artifact = AlignmentArtifact.model_validate(repaired)
        validate_itemized_plan(artifact, 'assertTrue(old())', 'old', 'new', 'public getter')

    def test_retry_identifies_ambiguous_source_and_recovers_with_real_change_evidence(self):
        invalid = self.plan()
        invalid['decisions'][1]['evidence'] = [{'source': 'production_diff', 'text': 'getter'}]
        corrected = deepcopy(invalid)
        corrected['decisions'][1]['evidence'] = [{'source': 'production_diff', 'text': 'new'}]

        class FakeLLM:
            def __init__(self):
                self.responses = iter([invalid, corrected])
                self.messages = []
            def clear_history(self):
                pass
            def append_user_message(self, msg):
                self.messages.append(msg)
            def query(self):
                return next(self.responses)
            def parse_json_response(self, response):
                return response, None

        llm = FakeLLM()
        case = {'instance_id': 'case', 'test_info': {'old_code': 'assertTrue(old()); getter'},
                'product_info': {'old_code': 'old', 'new_code': 'new'}}
        plan = create_plan(case, llm, production_context='public getter')
        self.assertEqual('new', plan.decisions[1].evidence[0].text)
        self.assertIn('decisions[1].evidence[0]', llm.messages[1])
        self.assertIn('old_test, context', llm.messages[1])
        self.assertIn('NEW PRODUCTION (production_diff):\nnew', llm.messages[1])
        self.assertIn('cannot replace the required production_diff', llm.messages[1])

    def test_repeated_unsupported_evidence_still_fails_closed(self):
        invalid = self.plan()
        invalid['decisions'][1]['evidence'] = [{'source': 'production_diff', 'text': 'getter'}]

        class FakeLLM:
            def clear_history(self): pass
            def append_user_message(self, msg): pass
            def query(self): return deepcopy(invalid)
            def parse_json_response(self, response): return response, None

        case = {'instance_id': 'case', 'test_info': {'old_code': 'assertTrue(old()); getter'},
                'product_info': {'old_code': 'old', 'new_code': 'new'}}
        with self.assertRaisesRegex(ValueError, 'after three attempts'):
            create_plan(case, FakeLLM(), production_context='public getter')

    def test_exhausted_plan_is_recorded_as_method_failure(self):
        info = semantic_plan_failure_info(ValueError('invalid plan'))
        self.assertEqual(-2, info['state'])
        self.assertEqual('semantic_plan_invalid', info['failure_reason'])
        self.assertTrue(info['semantic_alignment'])
        self.assertIsNone(info['line_coverage'])
        self.assertIsNone(info['new_test'])

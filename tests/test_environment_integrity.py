from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import sys
from unittest.mock import patch

from core.env.environment import Environment, run_candidate_test


class EnvironmentIntegrityTest(unittest.TestCase):
    def test_candidate_timeout_stops_a_hanging_process(self):
        result, timed_out = run_candidate_test([sys.executable, '-c', 'import time; time.sleep(30)'], 0.2)
        self.assertTrue(timed_out)
        self.assertNotEqual(0, result.returncode)

    def test_candidate_completion_preserves_output_and_exit_code(self):
        result, timed_out = run_candidate_test([sys.executable, '-c', 'print("candidate output")'], 5)
        self.assertFalse(timed_out)
        self.assertEqual(0, result.returncode)
        self.assertIn('candidate output', result.stdout)

    def test_reference_test_must_match_exactly_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'subject' / 'Test.java'
            path.parent.mkdir()
            env = Environment()
            env.environment, env.project, env.source_class_test = directory, 'subject', 'Test.java'
            env.test_info = {'new_code': 'reference()'}
            for content in ('unrelated()', 'reference(); reference()'):
                path.write_text(content)
                with self.assertRaisesRegex(ValueError, 'exactly once'):
                    env.update_test('generated()')
                self.assertEqual(content, path.read_text())
            path.write_text('before reference() after')
            env.update_test('generated()')
            self.assertEqual('before generated() after', path.read_text())

    def test_checkout_failure_is_not_ignored(self):
        env = Environment()
        env.environment, env.project, env.commit = '/tmp', 'subject', 'a' * 40
        with patch('core.env.environment.subprocess.run', return_value=SimpleNamespace(returncode=1, stdout='checkout failed')):
            with self.assertRaisesRegex(RuntimeError, 'checkout failed'):
                env.switch()

    def test_crlf_reference_matches_universal_newline_source_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'subject' / 'Test.java'
            path.parent.mkdir()
            path.write_bytes(b'before\r\n@Test\r\nvoid x() {}\r\nafter\r\n')
            env = Environment()
            env.environment, env.project, env.source_class_test = directory, 'subject', 'Test.java'
            env.test_info = {'new_code': '@Test\r\nvoid x() {}'}
            env.update_test('replacement')
            self.assertEqual('before\nreplacement\nafter\n', path.read_text())

    def test_mismatched_reference_replaces_only_unique_annotated_method(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'subject' / 'Test.java'
            path.parent.mkdir()
            source = ('class Test {\n  @Test public void target() {\n'
                      '    // } braces in comments must not end the method\n'
                      '    assertEquals("}", value());\n  }\n'
                      '  @Test public void untouched() { assertTrue(true); }\n}\n')
            path.write_text(source)
            env = Environment()
            env.environment, env.project, env.source_class_test = directory, 'subject', 'Test.java'
            env.class_test = 'Test'
            env.test_info = {'new_code': '@Test public void target() { assertTrue(false); }'}
            env.update_test('@Test public void target() { assertTrue(true); }')
            result = path.read_text()
            self.assertIn('@Test public void target() { assertTrue(true); }', result)
            self.assertIn('@Test public void untouched() { assertTrue(true); }', result)
            self.assertTrue(env.reference_match['reference_mismatch'])
            self.assertEqual('unique_test_signature', env.reference_match['mode'])

    def test_ambiguous_signature_fails_without_touching_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'subject' / 'Test.java'
            path.parent.mkdir()
            source = 'class Test { @Test void x() {} @Test void x() {} }'
            path.write_text(source)
            env = Environment()
            env.environment, env.project, env.source_class_test = directory, 'subject', 'Test.java'
            env.class_test = 'Test'
            env.test_info = {'new_code': '@Test void x() { assertTrue(true); }'}
            with self.assertRaisesRegex(ValueError, 'unique test method'):
                env.update_test('@Test void x() {}')
            self.assertEqual(source, path.read_text())

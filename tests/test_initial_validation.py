import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from core.env.environment import Environment
from main import require_valid_initial_test, get_commit_summary


class InitialValidationTest(unittest.TestCase):
    def test_missing_commit_summary_is_explicitly_unavailable(self):
        self.assertEqual('Not provided.', get_commit_summary({}))
        self.assertEqual('fixed bug', get_commit_summary({'summary_commit': 'fixed bug'}))

    def test_failed_initial_test_stops_before_generation(self):
        with self.assertRaisesRegex(RuntimeError, 'Initial validation failed.*compiler failure'):
            require_valid_initial_test((0, 'compile error', 'compiler failure'))
        require_valid_initial_test((3, 'pass', ''))

    def test_failed_initial_execution_restores_working_directory(self):
        original = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'subject').mkdir()
            env = Environment()
            env.environment = directory
            env.project = 'subject'
            env.root = original
            env.console = Mock()
            with patch('core.env.environment.subprocess.run', side_effect=OSError('maven unavailable')):
                result = env.get_init_test_res()
            self.assertEqual(original, os.getcwd())
            self.assertEqual((0, 'initial validation error', 'maven unavailable'), result)

    def test_dependency_failure_is_not_reported_as_compile_failure_and_restores_cwd(self):
        original = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'subject').mkdir()
            env = Environment()
            env.environment, env.project, env.root = directory, 'subject', original
            env.console = Mock()
            env.package_test, env.class_test = 'p', 'TargetTest'
            env.target_class_test = 'missing/TargetTest.class'
            outputs = [SimpleNamespace(returncode=0, stdout='clean ok'),
                       SimpleNamespace(returncode=1, stdout='Could not resolve dependencies')]
            with patch('core.env.environment.subprocess.run', return_value=outputs[0]), \
                    patch('core.env.environment.run_candidate_test', return_value=(outputs[1], False)):
                with self.assertRaisesRegex(RuntimeError, 'before compiling.*Could not resolve dependencies'):
                    env.test()
            self.assertEqual(original, os.getcwd())

    def test_maven_failure_cannot_be_mistaken_for_passing_tests(self):
        original = os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory, 'subject')
            project.mkdir()
            (project / 'TargetTest.class').touch()
            (project / 'report.txt').write_text('Tests run: 1, Failures: 0, Errors: 0, Skipped: 0')
            env = Environment()
            env.environment, env.project, env.root = directory, 'subject', original
            env.console = Mock()
            env.package_test, env.class_test = 'p', 'TargetTest'
            env.target_class_test, env.unit_package_class_test = 'TargetTest.class', 'report.txt'
            outputs = [SimpleNamespace(returncode=0, stdout='clean ok'),
                       SimpleNamespace(returncode=1, stdout='unrelated reactor failure')]
            with patch('core.env.environment.subprocess.run', return_value=outputs[0]), \
                    patch('core.env.environment.run_candidate_test', return_value=(outputs[1], False)):
                with self.assertRaisesRegex(RuntimeError, 'despite a non-failing target report'):
                    env.test()
            self.assertEqual(original, os.getcwd())

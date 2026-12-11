import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from components import get_calling_context, get_test_context


class OptionalContextTest(unittest.TestCase):
    def test_first_test_method_has_no_previous_method(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'FirstTest.java'
            source.write_text('class FirstTest { @Test public void first() { assertTrue(true); } }')
            imports, setup, previous = get_test_context(str(source), '@Test public void first() { assertTrue(true); }')
            self.assertEqual('', previous)

    def test_missing_callgraph_returns_empty_context_and_restores_cwd(self):
        from core.agents.calling_context import get_calling_map
        original = os.getcwd()
        case = {'instance_id': 'sample'}
        def fail(_):
            os.chdir('/')
            raise FileNotFoundError('missing graph')
        with patch.object(get_calling_map, 'get_all_callmap', side_effect=fail):
            with self.assertWarnsRegex(RuntimeWarning, 'Calling context unavailable'):
                self.assertEqual('', get_calling_context(case, None))
        self.assertEqual(str(Path(__file__).resolve().parents[1]), os.getcwd())
        os.chdir(original)

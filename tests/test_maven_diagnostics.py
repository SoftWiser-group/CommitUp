import unittest
import tempfile
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.utils.maven_diagnostics import compiler_diagnostics, retry_unforked_diagnostics


class MavenDiagnosticsTest(unittest.TestCase):
    def test_preserves_prefixed_symbol_and_unprefixed_location(self):
        output = ('[INFO] Compiling\n[ERROR] COMPILATION ERROR :\n'
                  '[ERROR] /tmp/Foo.java:[3,2] error: cannot find symbol\n'
                  '[ERROR]   symbol: method getQueryCriterions()\n'
                  '  location: class CriteriaQuery\n'
                  '/tmp/Foo.java:[4,2] error: cannot find symbol\n'
                  '[ERROR]   symbol: method assertTrue(boolean)\n'
                  '[INFO] 2 errors\n[INFO] Reactor Summary\n')
        result = compiler_diagnostics(output)
        self.assertIn('symbol: method getQueryCriterions()', result)
        self.assertIn('location: class CriteriaQuery', result)
        self.assertIn('symbol: method assertTrue(boolean)', result)
        self.assertNotIn('Reactor Summary', result)

    def test_reports_non_compiler_maven_error(self):
        self.assertIn('Could not resolve dependencies', compiler_diagnostics('[INFO] x\n[ERROR] Could not resolve dependencies\n'))

    def test_retries_unforked_and_restores_original_pom(self):
        initial = '[ERROR] COMPILATION ERROR :\n[ERROR] Test.java: cannot find symbol\n[INFO] 1 error\n'
        detailed = initial.replace('[INFO] 1 error', '  symbol: method missing()\n  location: class Query\n[INFO] 1 error')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'pom.xml'
            original = '<project><plugin><artifactId>maven-compiler-plugin</artifactId><configuration><fork>true</fork></configuration></plugin></project>'
            path.write_text(original)
            def run(*args, **kwargs):
                self.assertIn('<fork>false</fork>', path.read_text())
                return SimpleNamespace(stdout=detailed)
            with patch('core.utils.maven_diagnostics.subprocess.run', side_effect=run):
                result = retry_unforked_diagnostics(initial, Path(directory), 'p/Test')
            self.assertIn('symbol: method missing()', result)
            self.assertEqual(original, path.read_text())

    def test_no_retry_when_symbol_already_available(self):
        with patch('core.utils.maven_diagnostics.subprocess.run') as run:
            retry_unforked_diagnostics('[ERROR] cannot find symbol\n[ERROR] symbol: method foo()', Path('/missing'), 'T')
            run.assert_not_called()

    def test_diagnostic_timeout_restores_pom_and_keeps_original_error(self):
        initial = '[ERROR] COMPILATION ERROR :\n[ERROR] Test.java: cannot find symbol\n[INFO] 1 error\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'pom.xml'
            original = '<plugin><artifactId>maven-compiler-plugin</artifactId><configuration><fork>true</fork></configuration></plugin>'
            path.write_text(original)
            with patch('core.utils.maven_diagnostics.subprocess.run', side_effect=subprocess.TimeoutExpired('mvn', 180)):
                result = retry_unforked_diagnostics(initial, Path(directory), 'T')
            self.assertIn('cannot find symbol', result)
            self.assertEqual(original, path.read_text())

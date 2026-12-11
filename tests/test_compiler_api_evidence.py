import tempfile
import unittest
from pathlib import Path

from core.semantic_alignment.compiler_api_evidence import compiler_api_evidence


class CompilerApiEvidenceTest(unittest.TestCase):
    def test_uses_exact_compiler_owner_and_source_declarations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'module/src/main/java/example/Err.java'
            source.parent.mkdir(parents=True)
            source.write_text('package example; public class Err {\n public static int FILE_MISSING;\n public static int OTHER;\n}', encoding='utf-8')
            diagnostic = 'cannot find symbol\n  symbol:   variable FILE_NOT_FOUND\n  location: class example.Err'
            evidence = compiler_api_evidence(diagnostic, root)
            self.assertIn('FILE_MISSING', evidence)
            self.assertIn('module/src/main/java/example/Err.java', evidence)
            self.assertIn('similarity only', evidence)
            self.assertNotIn('line 2: public static int FILE_NOT_FOUND', evidence)

    def test_ambiguous_or_unidentified_owner_is_not_guessed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for module in ('a', 'b'):
                source = root / module / 'src/main/java/example/Err.java'
                source.parent.mkdir(parents=True)
                source.write_text('package example; class Err { int FOUND; }', encoding='utf-8')
            self.assertEqual('', compiler_api_evidence('symbol: variable MISSING\nlocation: class example.Err', root))
            self.assertEqual('', compiler_api_evidence('cannot find symbol', root))

    def test_enum_constant_without_javalang_position_is_found(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'src/main/java/example/Err.java'
            source.parent.mkdir(parents=True)
            source.write_text('package example; public enum Err {\n FILE_NOT_FOUND_X("missing"),\n OTHER("other");\n Err(String s) {}\n}', encoding='utf-8')
            evidence = compiler_api_evidence('symbol: variable FILE_NOT_FOUND\nlocation: class example.Err', root)
            self.assertIn('line 2: FILE_NOT_FOUND_X("missing")', evidence)

    def test_unqualified_symbol_follows_explicit_static_wildcard_import(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'src/main/java/example/QueryError.java'
            source.parent.mkdir(parents=True)
            source.write_text('package example; public enum QueryError {\n DB_INDEX_X;\n}', encoding='utf-8')
            test = root / 'src/test/java/example/DbTest.java'
            test.parent.mkdir(parents=True)
            test.write_text('package example; import static example.QueryError.*; class DbTest {}', encoding='utf-8')
            evidence = compiler_api_evidence('symbol: variable BXDB_INDEX_X\nlocation: class example.DbTest', root)
            self.assertIn('QueryError.java', evidence)
            self.assertIn('DB_INDEX_X', evidence)


if __name__ == '__main__':
    unittest.main()

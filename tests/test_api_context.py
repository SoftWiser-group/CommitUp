import tempfile
import unittest
from pathlib import Path

from core.semantic_alignment.api_context import related_public_methods, related_public_method_source, referenced_field_source, dependency_implementation_source


class ApiContextTest(unittest.TestCase):
    def test_new_public_api_is_found_without_leaking_private_methods(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'Query.java'
            path.write_text('class Query { public Object getQueryCriterion() { return null; } private Object getQueryCriterions() { return null; } }')
            result = related_public_methods('@Test public void t() { assertTrue(q.getQueryCriterions()); }', path)
            self.assertIn('getQueryCriterion', result)
            self.assertNotIn('getQueryCriterions', result)

    def test_missing_class_does_not_select_another_class(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'Query.java'
            path.write_text('class Other { public void foo() {} }')
            self.assertEqual([], related_public_methods('@Test public void t() { q.foo(); }', path))

    def test_source_includes_public_method_body_without_adjacent_private_method(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'Query.java'
            path.write_text('class Query { public Object getQueryCriterion() { return criterion; } private void secret() {} }')
            result = related_public_method_source('@Test public void t() { q.getQueryCriterions(); }', path)
            self.assertIn('public Object getQueryCriterion()', result)
            self.assertIn('return criterion;', result)
            self.assertNotIn('secret', result)

    def test_changed_method_field_initializer_is_supplied(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'Query.java'
            path.write_text('class Query { private Object criterion = empty(); private int unrelated = 1; public void add() { criterion = update(); } }')
            result = referenced_field_source('public void add() { criterion = update(); }', path)
            self.assertIn('criterion = empty()', result)
            self.assertNotIn('unrelated', result)

    def test_finds_possible_main_source_implementations_without_test_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'src' / 'main' / 'java'
            root.mkdir(parents=True)
            path = root / 'Query.java'
            path.write_text('class Query { Criterion criterion = maker.empty(); Maker maker; void add(){ criterion = criterion.and(x); } }')
            (root / 'Empty.java').write_text('class Empty implements Criterion { public Criterion and(Criterion x) { return x; } }')
            test_dir = Path(directory) / 'src' / 'test' / 'java'
            test_dir.mkdir(parents=True)
            (test_dir / 'Leak.java').write_text('class Leak implements Criterion { public Criterion and(Criterion x) { return null; } }')
            result = dependency_implementation_source('void add(){ criterion = criterion.and(x); }', path)
            self.assertIn('Empty', result)
            self.assertIn('return x;', result)
            self.assertIn('returns its argument directly', result)
            self.assertNotIn('Leak', result)

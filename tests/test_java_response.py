import unittest
from core.llms.base_model import BaseLLM


class JavaResponseTest(unittest.TestCase):
    def test_selects_real_test_after_echoed_nested_fence(self):
        text = '```java\n<Your Updated Test Code>\n```java\n@Test\npublic void t() { assertTrue(true); }\n```'
        result, error = BaseLLM.parse_java_response(text)
        self.assertIsNone(error)
        self.assertTrue(result.startswith('@Test'))

    def test_regular_code_without_test_annotation_remains_supported(self):
        result, error = BaseLLM.parse_java_response('```java\npublic void helper() {}\n```')
        self.assertIsNone(error)
        self.assertEqual('public void helper() {}', result)

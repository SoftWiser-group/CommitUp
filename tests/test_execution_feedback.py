import unittest
from types import SimpleNamespace

from core.semantic_alignment.execution_feedback import execution_feedback


class ExecutionFeedbackTest(unittest.TestCase):
    def setUp(self):
        self.candidate = ('@Test\npublic void testWrite() {\n'
                          '  writeFile();\n  verifyContent();\n  cleanup();\n}')
        self.source = '\n' * 20 + self.candidate + '\n'
        self.plan = SimpleNamespace(
            old_semantics=[SimpleNamespace(id='s1', evidence=[
                SimpleNamespace(source='old_test', text='verifyContent')])],
            decisions=[SimpleNamespace(id='d1', old_semantic_ids=['s1'])])
        self.report = '''Tests run: 2, Failures: 1, Errors: 1, Skipped: 0
testWrite(example.FileTest)  Time elapsed: 0.1 sec <<< ERROR!
java.lang.IllegalArgumentException: bad argument
    at example.FileTest.testWrite(FileTest.java:24)

testOther(example.FileTest)  Time elapsed: 0.1 sec <<< FAILURE!
java.lang.AssertionError: expected 1 but was 2
    at example.FileTest.testOther(FileTest.java:90)
'''

    def test_separates_failures_and_maps_verified_target_line(self):
        text = execution_feedback(self.report, self.candidate, self.source, 'example.FileTest', self.plan)
        self.assertIn('example.FileTest.testWrite (generated target)', text)
        self.assertIn('source line 24: verifyContent();', text)
        self.assertIn('23: writeFile();', text)
        self.assertIn('s1 (decisions: d1', text)
        self.assertIn('example.FileTest.testOther (another test', text)
        self.assertIn('java.lang.AssertionError: expected 1 but was 2', text)

    def test_does_not_use_ambiguous_or_out_of_range_source(self):
        text = execution_feedback(self.report, self.candidate, self.source + self.candidate,
                                  'example.FileTest', self.plan)
        self.assertIn('source is missing or not unique', text)
        self.assertNotIn('Verified stack frame', text)
        text = execution_feedback(self.report.replace('FileTest.java:24', 'FileTest.java:50'),
                                  self.candidate, self.source, 'example.FileTest', self.plan)
        self.assertIn('No stack frame could be verified', text)

    def test_unknown_report_and_repeated_evidence_do_not_invent_links(self):
        self.assertIn('unavailable', execution_feedback('no frames', self.candidate,
                                                       self.source, 'example.FileTest', self.plan))
        candidate = self.candidate.replace('  cleanup();', '  verifyContent();')
        text = execution_feedback(self.report, candidate, '\n' * 20 + candidate,
                                  'example.FileTest', self.plan)
        self.assertIn('none established', text)


if __name__ == '__main__':
    unittest.main()

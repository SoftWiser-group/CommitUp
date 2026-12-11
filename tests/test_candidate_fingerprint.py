import unittest

from core.agents.update.generate_with_comments_and_reflection import candidate_fingerprint


class CandidateFingerprintTest(unittest.TestCase):
    def test_whitespace_and_comments_do_not_hide_repeat(self):
        self.assertEqual(candidate_fingerprint('void t(){ assertEquals("a", value); }'),
                         candidate_fingerprint('void t() { /* retry */ assertEquals( "a",value ); }'))

    def test_string_literal_changes_are_not_discarded(self):
        self.assertNotEqual(candidate_fingerprint('void t(){assertEquals("a b", value);}'),
                            candidate_fingerprint('void t(){assertEquals("ab", value);}'))

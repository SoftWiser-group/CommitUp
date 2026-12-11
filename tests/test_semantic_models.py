import unittest

from pydantic import ValidationError

from core.semantic_alignment.models import AlignmentArtifact


class AlignmentArtifactTest(unittest.TestCase):
    def sample(self):
        return {
            "case_id": "example",
            "old_semantics": [{"id": "s1", "scenario": "query", "action": "call", "expectation": "equal", "evidence": [{"source": "old_test", "text": "assertEquals"}]}],
            "decisions": [{"id": "d1", "action": "modify", "old_semantic_ids": ["s1"], "target_semantics": "check result", "rationale": "API changed", "evidence": [{"source": "production_diff", "text": "+newMethod()"}]}],
        }

    def test_json_roundtrip_and_distinct_coverage_metrics(self):
        artifact = AlignmentArtifact.model_validate(self.sample())
        self.assertEqual(artifact, AlignmentArtifact.model_validate_json(artifact.model_dump_json()))
        self.assertEqual(artifact.execution.status, "not_run")
        self.assertIsNone(artifact.execution.changed_line_coverage)

    def test_unknown_reference_is_rejected(self):
        data = self.sample()
        data["decisions"][0]["old_semantic_ids"] = ["missing"]
        with self.assertRaises(ValidationError):
            AlignmentArtifact.model_validate(data)

    def test_add_must_not_reference_old_semantics(self):
        data = self.sample()
        data["decisions"][0]["action"] = "add"
        with self.assertRaises(ValidationError):
            AlignmentArtifact.model_validate(data)

    def test_assessment_must_reference_a_decision(self):
        data = self.sample()
        data["assessments"] = [{"decision_id": "missing", "verdict": "uncertain", "explanation": "insufficient evidence"}]
        with self.assertRaises(ValidationError):
            AlignmentArtifact.model_validate(data)


if __name__ == "__main__":
    unittest.main()

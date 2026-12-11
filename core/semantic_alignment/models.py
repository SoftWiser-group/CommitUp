"""Versioned, validated records shared by semantic-alignment stages."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Evidence(Record):
    source: Literal["old_test", "production_diff", "context", "generated_test"]
    text: str = Field(min_length=1)
    file: str | None = None
    start_line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_lines(self):
        if self.end_line is not None and (self.start_line is None or self.end_line < self.start_line):
            raise ValueError("end_line requires a start_line no greater than end_line")
        return self


class SemanticUnit(Record):
    id: str = Field(min_length=1)
    scenario: str = Field(min_length=1)
    action: str = Field(min_length=1)
    expectation: str = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)


class ChangeInformation(Record):
    description: str = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)
    uncertainty: str | None = None


class AlignmentAction(str, Enum):
    PRESERVE = "preserve"
    MODIFY = "modify"
    ADD = "add"
    DELETE = "delete"
    UNCERTAIN = "uncertain"


class AlignmentDecision(Record):
    id: str = Field(min_length=1)
    action: AlignmentAction
    old_semantic_ids: list[str] = Field(default_factory=list)
    target_semantics: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    evidence: list[Evidence] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_action(self):
        if self.action == AlignmentAction.ADD and self.old_semantic_ids:
            raise ValueError("add must not reference old semantic units")
        if self.action != AlignmentAction.ADD and not self.old_semantic_ids:
            raise ValueError("non-add decisions must reference an old semantic unit")
        if len(self.old_semantic_ids) != len(set(self.old_semantic_ids)):
            raise ValueError("duplicate old semantic references")
        return self


class SemanticAssessment(Record):
    decision_id: str = Field(min_length=1)
    verdict: Literal["consistent", "inconsistent", "uncertain"]
    explanation: str = Field(min_length=1)
    evidence: list[Evidence] = Field(default_factory=list)


class ExecutionResult(Record):
    status: Literal["passed", "failed", "error", "not_run"]
    detail: str | None = None
    class_line_coverage: float | None = Field(default=None, ge=0, le=1)
    changed_line_coverage: float | None = Field(default=None, ge=0, le=1)


class AlignmentArtifact(Record):
    schema_version: Literal["1.0"] = "1.0"
    case_id: str = Field(min_length=1)
    old_semantics: list[SemanticUnit] = Field(default_factory=list)
    changes: list[ChangeInformation] = Field(default_factory=list)
    decisions: list[AlignmentDecision] = Field(default_factory=list)
    assessments: list[SemanticAssessment] = Field(default_factory=list)
    execution: ExecutionResult = Field(default_factory=lambda: ExecutionResult(status="not_run"))

    @model_validator(mode="after")
    def validate_references(self):
        unit_ids = [unit.id for unit in self.old_semantics]
        decision_ids = [decision.id for decision in self.decisions]
        assessment_ids = [assessment.decision_id for assessment in self.assessments]
        if len(unit_ids) != len(set(unit_ids)) or len(decision_ids) != len(set(decision_ids)):
            raise ValueError("semantic unit and decision IDs must be unique")
        if len(assessment_ids) != len(set(assessment_ids)):
            raise ValueError("only one assessment is allowed per decision")
        if any(ref not in unit_ids for d in self.decisions for ref in d.old_semantic_ids):
            raise ValueError("decision references an unknown old semantic unit")
        if any(ref not in decision_ids for ref in assessment_ids):
            raise ValueError("assessment references an unknown decision")
        return self

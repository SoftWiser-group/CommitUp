# Semantic alignment records

`models.py` defines version 1.0 of the experimental intermediate format. It
records old test semantics, change evidence, alignment decisions, model
assessments, and execution outcomes separately. An `uncertain` decision is
available when evidence is insufficient. Class and changed-line coverage are
separate optional fields; an unavailable measurement must remain null.

Each semantic unit and decision has a unique ID. Non-add decisions refer to
existing old semantic IDs; an add decision must not. Assessments refer to an
existing decision. Evidence is supplied by the producing stage and is not
automatically proven correct by schema validation.

The optional `--semantic-alignment` workflow produces a plan before generation,
checks evidence against the supplied source ignoring whitespace, and adds the
plan to the generation prompt. Each identified old semantic must have exactly
one preserve, modify, delete, or uncertain decision; additions have no old
semantic reference. Modify, add and delete decisions require quoted production
change evidence, and each old semantic requires old-test evidence. These checks
establish traceability, not semantic correctness or completeness of extraction.
A Java AST guard rejects a candidate with no
recognized assertion when the old method contains one. This is a structural
check, not semantic verification; assertions can still be weak or unrelated.
Planning failure terminates the run. `semantic_plan.json` is a planning snapshot:
its execution status is `not_run`; actual results are in `result.json`. The
workflow does not change the original coverage criterion.

When a quoted citation is absent from its declared source, retry feedback names
the precise record and evidence index, reports which supplied inputs contain
the text, and repeats bounded excerpts of the original inputs. It asks the model
to correct the citation without inventing evidence. There are still at most
three planning attempts, and invalid plans are not accepted. Matching
`production_diff` checks either supplied production method text, not whether a
substring occurs on a changed line; nor does textual matching establish that
the citation logically supports the decision.

The experimental workflow also supplies public method names from the new
production class when their names resemble calls in the old test. It also
supplies bounded source excerpts for up to four matching public methods.
This uses only the old test and production source, not the developer's updated
test. Name similarity does not establish that methods have equivalent behavior;
the excerpts are evidence for the model, not an automatic proof.

Planning receives the old test's setup and declarations of fields referenced by
the changed production method. These are contextual evidence, not the developer's
updated test. The prompt distinguishes the existing test scenario from potential
additional scenarios. After a failed candidate, feedback includes the plan and
API excerpts again, and token-identical failed candidates are not recompiled.

When Maven reports `cannot find symbol` without a symbol name and the root pom
explicitly configures the compiler plugin with `fork=true`, the shared validator
tries one non-forked diagnostic run and restores the pom. The original build
result remains authoritative. This fallback may add build time, and is not
guaranteed to work for other Maven configurations or interrupted processes.

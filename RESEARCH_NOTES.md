# CommitUp research and local reproduction notes

CommitUp updates an obsolete Java test method after its production method changes.
The ASE 2025 paper describes three stages: understanding the production and test
changes, retrieving a similar co-evolution example with BM25 and a neural
reranker, and generating an updated test with execution feedback. The input is
the old and new production method plus the old test; the developer's new test
is used as ground truth for evaluation.

The bundled benchmark has 248 cases from 15 repositories. `inspect_benchmark.py`
can inspect it without invoking a model or modifying a checkout. The first case
uses repository `dddlib` at `32f7a3d1d6d33c31e154fe893ab8ea3b73b32389`.

The complete pipeline requires the benchmark checkout, a compatible LLM,
the `bge-reranker-v2-gemma` model, Maven, and Java 15+ for call-graph generation.
Its evaluation changes files and forcibly resets and checks out commits in the
benchmark repository. Use disposable repositories. The paper's reported results
are published findings; local benchmark results must be measured independently.

Paper: https://conf.researchr.org/details/ase-2025/ase-2025-papers/133/Comprehend-Imitate-and-then-Update-Unleashing-the-Power-of-LLMs-in-Test-Suite-Evol

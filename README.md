# claimtest

Unit tests for the claims in your paper.

## Motivation

AI models are now good at finding mistakes in scientific papers. LLM-based tools
have caught calculation errors in published work [1], and AI agents have found
errors in decades-old papers and reference data [2]. Used on our own work, the
same tools can catch mistakes before submission: in older papers, and in
manuscripts still in preparation. Checking what AI produces, and what we
produce with it, is becoming one of the main bottlenecks of research, and
groups have started to build their own setups for it [3, 4].

I am a computational physicist. My papers are a mix of equations, simulation
code and figures, written over years and by several people. The equations in
the manuscript and the ones in the code slowly drift apart: a coefficient is
fixed in one script but not in its copy, a formula is corrected in the text but
not in the figure script. I wanted a way to write down what the paper claims
and have the computer tell me, every time something changes, whether the code
and the maths still agree with it.

## Approach

If you know `pytest`, the idea is the same. pytest is one program that works
for every Python project, and each project writes its own test files.
claimtest is one program that works for every paper, and each paper keeps its
own claim tests.

You never edit claimtest itself (`src/`) or the skills (`claude/`) for a new
paper. Each paper gets its own files, in its own repository:

| file | what it holds | made by |
|---|---|---|
| `claimtest.toml` | where the manuscript, the .bib files and the code are | `claimtest init`, then you edit the paths |
| `claims.toml` | the list of claims: for each, a sentence, a piece of the paragraph it lives in, and the command that tests it | `claimtest init` writes it empty; you add claims, by hand or with the `claim-add` skill |
| test scripts | one small script per claim, written for that paper; it exits with 0 if the claim holds, 1 if not | you, or Claude with `claim-add` |
| `.claimtest/` | the results of every run, with the git commit | `claimtest claims check` |
| `claims.lock.json` | the paragraphs a person has read and accepted | `claimtest claims accept` |

`claimtest init [folder]` puts the first two files in the folder you give it
(the current one by default). Later, every command finds `claimtest.toml` by
looking in the current folder and its parents, and one folder down at each
level, so you can run it from anywhere in the repository. The search stays
inside the repository.

How they are used afterwards:

- `claimtest status`, `tex`, `refs` and `decay` only need `claimtest.toml`.
- `claimtest claims check` reads `claims.toml`. For each claim it finds the
  paragraph in the manuscript, runs the test script, gives a status and saves
  it in `.claimtest/`.
- `claimtest claims accept <id>` is for a person who has read the paragraph.
  It records the paragraph in `claims.lock.json`. If the paragraph is edited
  later, the claim becomes STALE until it is read and accepted again.

`docs/example-walkthrough.md` goes through all of this on the small project in
`examples/toy-paper/`.

| status | meaning |
|---|---|
| PASS | the test passes, and the paragraph has not changed since it was accepted |
| FAIL | the paper and the code or maths disagree |
| NEW | the test passes, but nobody has accepted the paragraph yet |
| STALE | the test passes, but the paragraph was edited since it was accepted |
| MISSING | the anchor text is no longer in the paper |
| OPEN | a claim written down, without a test yet |
| KNOWN-FAIL | a disagreement already known (`expect = "fail"`) |
| FIXED? | a known disagreement now passes |
| ERROR | the test could not run |

A note on safety: `claimtest claims check` runs the commands written in
`claims.toml`, like any test runner. Only run it on repositories you trust.

## Checks that need no setup

Some problems are the same in every paper, so these work without any claims:

```
claimtest status            overview: sections, open \todo comments, problems, claims
claimtest tex               undefined labels, missing figures, empty captions, (ref) placeholders
claimtest refs [--online]   citations missing from the .bib; --online checks DOIs at Crossref
claimtest decay             the same variable defined with different formulas in different scripts
```

The last one is useful on its own: copies of a simulation script that drifted apart are a common source of mistakes.

## With Claude Code

`claude/` has skills and agents that use claimtest. They are the same for every paper.

- `ms-status`: where the paper stands and what to do next
- `ms-audit`: read the paper and the code side by side, report disagreements, propose claims
- `claim-add`: write a test for a claim and add it to the ledger
- `refs-verify`: check that cited papers support the sentences citing them
- `result-skeptic`, `plot-reviewer`: a critical second reading of a result or a figure

## Install

```bash
uv tool install -e .
claimtest install-skills --user     # makes the skills available in Claude Code
```

To try it on the example: `cd examples/toy-paper && claimtest status && claimtest claims check`.
To run the tests of claimtest itself: `uv pip install -e ".[dev]" && pytest`.

## References

1. E. Gibney, "AI tools are spotting errors in research papers: inside a growing movement", *Nature* (2025), doi:10.1038/d41586-025-00648-5. [nature.com](https://www.nature.com/articles/d41586-025-00648-5) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/40055560/)
2. C. Stokel-Walker, "AI agents are checking the scientific literature — and spotting decades-old errors", *Nature* 656, 278–279 (2026), doi:10.1038/d41586-026-02235-8. [nature.com](https://www.nature.com/articles/d41586-026-02235-8) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/42562915/)
3. J. Dinneen, "'Everybody could become a PI': Google research chief on how AI is changing science", *Nature* (2026), doi:10.1038/d41586-026-04157-x. [nature.com](https://www.nature.com/articles/d41586-026-04157-x) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/43235006/)
4. E. Matsen, "Bipartite: manuscript-driven development with a team of agents" (2026). [matsen.fredhutch.org](https://matsen.fredhutch.org/general/2026/06/06/bipartite.html)

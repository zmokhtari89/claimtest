---
name: claim-add
description: Add a claim from the manuscript to the claimtest claim ledger, with an executable check script. Use when the user wants a statement, formula or number in the paper to be verified automatically, or after an audit finding.
---

# Add a claim to the ledger

A claim ties a piece of manuscript text to a check that runs. When the text changes, the claim turns STALE; when the code or maths stops supporting it, the check fails.

## Steps

1. Agree with the user on the claim in one sentence, and on what would count as evidence.
2. Pick an anchor: a short, distinctive piece of the paragraph (a formula or phrase), copied from the `.tex` source. Whitespace does not matter; LaTeX backslashes must be doubled in TOML (`\\frac`).
3. Write the check script in the project's calculations folder (look at `claimtest.toml`'s neighbourhood and existing checks; e.g. `calculations/claims/check_<id>.py`):
   - exit 0 = claim supported, exit 1 = not supported, other = could not run;
   - print the numbers it compared, so a FAIL explains itself;
   - read code with `ast` rather than executing heavy simulation scripts; reuse the project's existing derivation code where it exists;
   - keep it fast (seconds). Long checks get `timeout = ...` and a note.
4. Add the entry to the ledger file named in `claimtest.toml` (`claims = ...`):
   ```toml
   [[claim]]
   id = "short-id"
   statement = "One sentence."
   anchor = { file = "path/to/paper.tex", text = "distinctive text" }
   check = "{python} calculations/claims/check_short_id.py"
   # expect = "fail"   # only for a known, documented disagreement
   note = "Context, dates, who must confirm."
   ```
   A claim without `check` is OPEN: written down, not yet verifiable.
5. Run `claimtest claims check <id>`. Show the output.
6. If it passes, tell the user to re-read the paragraph and run `claimtest claims accept <id>`. Do not accept for them.

## Rules
- A check must test the claim, not restate it. If the check only reads a number back from the paper, say so in `note`.
- Follow the project's own procedure for new calculation files (some projects want a one-line note in their plan).

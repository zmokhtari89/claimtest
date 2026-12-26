---
name: ms-audit
description: Audit a manuscript against the code and maths that produced it — find formulas, coefficients, parameter values and claims in the paper that the code or derivations do not support. Use when the user asks to audit the paper, check paper vs code, look for drift, or before sending a draft to co-authors.
---

# Manuscript ↔ code audit

Goal: find places where the paper and the code/maths disagree, and turn each one into a claim in the ledger with an executable check, so the disagreement cannot silently come back.

## Steps

1. Run the automatic scans and read their output:
   - `claimtest claims check` — the existing ledger;
   - `claimtest decay` — especially "Same name, different formula": copies of a script that drifted apart;
   - `claimtest tex` — undefined labels, missing figures, placeholders.
2. Read the manuscript's model and methods (equations, parameter tables, figure captions with parameter values). For each equation or number, find the code that implements or produced it (`grep` for variable names; simulation scripts, notebooks, figure scripts).
3. Compare, in parallel where possible (one subagent per section is fine for long papers):
   - coefficients after making the code dimensionless the same way as the paper;
   - parameter values in captions vs. the run scripts or saved parameter files;
   - extra or missing terms (e.g. diffusion added in code only);
   - the formula drawn in a figure script vs. the formula in the text;
   - stated methods (time stepper, resolution, boundary conditions) vs. code.
4. For each disagreement, write a finding: `paper file:line` ↔ `code file:line`, what differs, and whether it changes a result (if unknown, say so).
5. Propose a ledger entry for each finding (see the `claim-add` skill). Write the check script only if the user agrees.
6. Summarise: findings ranked by impact on the paper's main claims; questions that belong to co-authors go in a separate list.

## Rules
- Never edit the manuscript or the simulation code in this skill. Report.
- A mismatch is a finding, not a verdict: the paper may be right and the code wrong, or the reverse, or the script may be unused. Say which script produced which figure only if you can show it.
- Quote every location as `file:line`.

---
name: ms-status
description: Show where a manuscript project stands (sections, open comments, lint, references, claim ledger) and propose the next step. Use when the user asks "where are we with the paper", "status", or starts a session on a paper repo that has a claimtest.toml.
---

# Manuscript status

Goal: give the user a short, honest picture of the paper's state and one or two next steps. The manuscript is the source of truth.

## Steps

1. Find the project: run `claimtest status` from the repo (it searches upward for `claimtest.toml`; pass `-c path/to/claimtest.toml` otherwise). If `claimtest` is missing, say so and stop.
2. Read the project's own notes if they exist (e.g. a `CLAUDE.md`, a plan or summary file next to `claimtest.toml`). Respect their procedure and scope.
3. If the last claim run is older than the last commit, or never ran, run `claimtest claims check` (fast checks only; ask first if a check is known to be slow).
4. Report, in this order and briefly:
   - one line on the overall state;
   - claims that FAIL, ERROR, MISSING or FIXED? (these are the most important: the paper says something the maths/code does not support);
   - claims that are NEW or STALE (a human must re-read the paragraph, then `claimtest claims accept <id>`; never accept on the user's behalf);
   - sections that are empty or stubs, empty captions, citation placeholders;
   - open comments addressed to the user (e.g. `\zm{}`), grouped;
5. Propose the next one or two steps, checked against the project's agreed scope. Do not start them.

## Rules
- Quote locations as `file:line`.
- Do not edit the manuscript in this skill.
- Mark guesses as guesses. Do not invent results.

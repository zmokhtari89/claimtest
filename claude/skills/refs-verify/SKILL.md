---
name: refs-verify
description: Check a manuscript's references — missing and duplicate keys, DOIs that resolve to a different paper, and whether a cited paper actually supports the sentence that cites it. Use when the user asks to check citations or references, or before submission.
---

# Verify references

## Steps

1. Run `claimtest refs`. Report undefined keys (they print as `?`), duplicate keys and duplicate DOIs first.
2. With the user's OK (it sends DOIs to Crossref), run `claimtest refs --online` and report DOIs that do not resolve or resolve to a different title.
3. Citation support (the important part): for sentences the user selects, or the claims in the introduction and discussion,
   - find the cited paper (Semantic Scholar, the DOI page, or an MCP literature tool if one is configured);
   - read its abstract or the relevant section;
   - say whether it supports the sentence: yes / partly / no / cannot tell. Quote the supporting phrase briefly.
4. List placeholders such as `(ref)`, `[ref]` with a suggested reference for each, clearly marked as suggestions to verify.

## Rules
- Never invent a reference. Every suggested paper must be found and shown with its DOI or URL.
- Do not edit the .bib file or the manuscript without asking. Some projects keep a private .bib for new entries; check their notes.

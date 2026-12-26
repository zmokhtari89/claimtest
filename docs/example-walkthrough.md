---
title: "claimtest: a worked example"
subtitle: "Setting up one paper, step by step"
date: "26 December 2026"
---

This walks through the made-up project in `examples/toy-paper/`. All the output
shown is real output from that project.

# 1. The files a paper needs

Nothing in the claimtest program itself (`src/`) or in the Claude Code skills
(`claude/`) changes from paper to paper. Each paper gets its own files, kept in
the paper's repository:

| File | What it holds | How it is made |
|---|---|---|
| `claimtest.toml` | where the manuscript, the .bib files and the code are | `claimtest init` writes a template; you edit the paths |
| `claims.toml` | the list of claims (the ledger) | `claimtest init` writes it empty, with an example in comments; you add claims by hand or with the `claim-add` skill |
| test scripts, e.g. `checks/check_diffusion.py` | one script per claim, testing that claim | you write them, or Claude writes them with `claim-add` |
| `.claimtest/` | saved results of every run | made by `claimtest claims check` |
| `claims.lock.json` | which paragraphs a person has read and accepted | made by `claimtest claims accept` |

# 2. Where the files go, and how the program finds them

**You choose the folder.** `claimtest init` writes `claimtest.toml` and
`claims.toml` into the folder you give it, or into the current folder if you
give none:

```
$ claimtest init notes
wrote notes/claimtest.toml  (edit the paths in it)
wrote notes/claims.toml  (empty claim ledger, with an example in comments)
next: `claimtest status`
```

A good choice is the repository's top folder, or a notes folder inside it.

**Finding them later.** Every claimtest command first looks for
`claimtest.toml`. It starts in the folder you are in and goes up, one parent
folder at a time. At each level it also looks one folder down. So in

```
my-paper/
├── notes/claimtest.toml
├── paper/main.tex
└── code/
```

the file is found whether you run the command in `my-paper/`, in `paper/`,
or in `code/`. You can also point to it directly:
`claimtest -c notes/claimtest.toml status`.

**Paths inside the files.**

- In `claimtest.toml`, `root` is the paper's top folder, written relative to
  `claimtest.toml` itself. The other paths (`manuscript`, `bib`, `code`) are
  relative to `root`.
- `claims = "claims.toml"` says where the ledger is, relative to
  `claimtest.toml`.
- Test commands in the ledger run from `root`.
- `.claimtest/` is made next to `claimtest.toml`, and `claims.lock.json`
  next to `claims.toml`.

# 3. Step 1: the settings file

In the toy project, `claimtest.toml` sits in the top folder, so `root = "."`:

```toml
[project]
name = "Toy paper: damped random walkers"
root = "."
manuscript = "paper/main.tex"
bib = ["paper/refs.bib"]
code = ["code"]
claims = "claims.toml"
python = "python3"
comment_macros = ["todo", "zm"]
graphics = ["figs"]
```

With only this file, the general checks already work:
`claimtest status`, `claimtest tex`, `claimtest refs`, `claimtest decay`.

# 4. Step 2: write a claim

The manuscript (`paper/main.tex`, line 13) says:

```latex
\partial_t \rho = D \Delta \rho - k \rho, \qquad D = \frac{v_0^2}{2 D_r},
```

The claim is: *the simulation code uses this D.* In `claims.toml`:

```toml
[[claim]]
id = "diffusion-coefficient"
statement = "Simulations use D = v0^2/(2 Dr)."
anchor = { file = "paper/main.tex", text = "D = \\frac{v_0^2}{2 D_r}" }
check = "{python} checks/check_diffusion.py"
```

- `anchor.text` is copied from the .tex file. claimtest uses it to find the
  paragraph. Spaces and line breaks do not matter. In TOML a backslash is
  written twice (`\\frac`).
- `check` is the command to run. `{python}` becomes the interpreter set in
  `claimtest.toml`.

# 5. Step 3: write the test

The test is an ordinary Python script, `checks/check_diffusion.py`. It knows
this paper's physics; claimtest does not. Its only duty is to exit with 0 if
the claim holds and 1 if it does not, and to print what it compared:

```python
import importlib, sys
sys.path.insert(0, "code")
ok = True
for name in ("simulate", "simulate_fast"):
    m = importlib.import_module(name)
    want = m.v0**2 / (2 * m.Dr)          # the formula in the paper
    good = abs(m.D - want) < 1e-12       # what the code uses
    print(f"{name}: D = {m.D}, paper = {want}  {'ok' if good else 'MISMATCH'}")
    ok &= good
sys.exit(0 if ok else 1)
```

# 6. Step 4: run the checks

```
$ claimtest claims check
| claim                   | status | where             |
|-------------------------|--------|-------------------|
| `half-life`             | NEW    | `paper/main.tex:19` |
| `diffusion-coefficient` | FAIL   | `paper/main.tex:13` |
| `simulations-agree`     | OPEN   | `paper/main.tex:20` |

## `diffusion-coefficient` — FAIL
simulate: D = 1.0, paper = 1.0  ok
simulate_fast: D = 0.5, paper = 1.0  MISMATCH
```

For each claim, claimtest:

1. reads the entry in `claims.toml`;
2. finds the anchor text in the manuscript and computes a fingerprint of its
   paragraph;
3. runs the test command;
4. gives a status, and saves the result with the git commit in `.claimtest/`.

What the three results mean here:

- `diffusion-coefficient` is **FAIL**: an old copy of the simulation,
  `simulate_fast.py`, uses a different D.
- `half-life` is **NEW**: its test passes, but no person has read and accepted
  the paragraph yet.
- `simulations-agree` is **OPEN**: the claim is written down but has no test yet.

The code for these four steps is in `src/claimtest/ledger.py`: `load_claims`,
`locate`, `run_check` and `check`.

# 7. Step 5: accept, and what happens after an edit

After reading the paragraph, you accept the claim:

```
$ claimtest claims accept half-life
accepted half-life

$ claimtest claims check half-life
| `half-life` | PASS | `paper/main.tex:19` |
```

Accepting stores the paragraph's fingerprint in `claims.lock.json`. Now change
the paragraph (here `\approx 1.39` becomes `\approx 1.4`) and check again:

```
$ claimtest claims check half-life
| `half-life` | STALE | `paper/main.tex:19` |
```

The test still passes, but the paragraph is no longer the one you accepted, so
claimtest asks you to read it again. If the code had changed so that the test
failed, the status would be FAIL instead.

# 8. Doing this with Claude Code

Steps 2 and 3 are where the thinking is, because they depend on the paper. In
Claude Code, the `claim-add` skill does both. You describe the claim in words,
for example

```
/claim-add the simulation uses the diffusion coefficient of Eq. 1
```

and it writes the test script and the `claims.toml` entry, runs the check, and
shows you the result. Accepting is left to you.

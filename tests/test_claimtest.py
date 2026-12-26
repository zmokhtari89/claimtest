"""Tests run against a copy of examples/toy-paper, which has planted problems:
a missing citation, an undefined label, a missing figure, an empty caption,
a placeholder, a drifted copy of the simulation, and a backup file."""
import json
import shutil
from pathlib import Path

import pytest

from claimtest import decay, ledger, refs, report
from claimtest.config import load
from claimtest.latex import Document, macro_calls, paragraph_at, strip_comments

TOY = Path(__file__).resolve().parents[1] / "examples" / "toy-paper"


@pytest.fixture
def project(tmp_path):
    dst = tmp_path / "toy"
    shutil.copytree(TOY, dst)
    return load(dst / "claimtest.toml")


# ------------------------------------------------------------------ latex
def test_strip_comments_keeps_lines_and_escaped_percent():
    t = "a % comment\n50\\% b % c\nd"
    assert strip_comments(t) == "a \n50\\% b \nd"


def test_macro_calls_nested_braces():
    calls = macro_calls(r"x \zm{see $\frac{a}{b}$ {nested}} y \todo{z}", ["zm", "todo"], Path("f"))
    assert [(c.name, c.arg) for c in calls] == [("zm", r"see $\frac{a}{b}$ {nested}"), ("todo", "z")]


def test_paragraph_at_ignores_whitespace_and_finds_line():
    raw = "intro\n\nfirst line\nthe   total\nmass decays\n\nend"
    block, line = paragraph_at(raw, "the total mass")
    assert "mass decays" in block and line == 4
    assert paragraph_at(raw, "not there") is None


def test_document_scans(project):
    doc = Document.load(project.manuscript)
    assert {k for k, _, _ in doc.citations()} == {"berg1993random", "missing2024key"}
    assert {l for l, _, _ in doc.labels()} == {"eq:model", "fig:decay"}
    assert "eq:solution" in {r for r, _, _ in doc.refs()}


# ------------------------------------------------------------------ lint
def test_tex_findings(project):
    rows = report.tex_findings(project, Document.load(project.manuscript))
    msgs = " | ".join(m for _, _, m in rows)
    assert "undefined label `eq:solution`" in msgs
    assert "figure file not found: `decay.png`" in msgs
    assert "caption is empty" in msgs
    assert "citation placeholder" in msgs


# ------------------------------------------------------------------ refs
def test_refs(project):
    rep = refs.analyse(Document.load(project.manuscript), project.bib)
    assert rep.undefined == ["missing2024key"]
    assert rep.unused == ["unused2020"]


def test_parse_bib_fields(project):
    e = {x.key: x for x in refs.parse_bib(project.bib[0])}
    assert e["berg1993random"].fields["title"] == "Random Walks in Biology"
    assert e["berg1993random"].fields["year"] == "1993"


# ------------------------------------------------------------------ decay
def test_decay_finds_divergent_formula_and_junk(project):
    rep = decay.audit(project.code)
    assert "D" in rep.divergent
    exprs = {d.expr for d in rep.divergent["D"]}
    assert exprs == {"v0**2/(2*Dr)", "v0**2/(4*Dr)"}
    assert "k" not in rep.divergent  # same value everywhere: not flagged
    assert any(p.name == "simulate.py~" for p in rep.junk)
    assert "mass" in rep.dup_functions


# ------------------------------------------------------------------ ledger
def test_claims_check_statuses(project):
    run = ledger.check(project)
    st = {r["id"]: r["status"] for r in run["results"]}
    assert st == {"half-life": "NEW", "diffusion-coefficient": "FAIL", "simulations-agree": "OPEN"}
    assert (project.state_dir / "latest.json").is_file()
    assert run["git"].keys() == {"commit", "dirty"}


def test_accept_then_stale_then_missing(project):
    ledger.accept(project, ["half-life"])
    assert ledger.check(project, ["half-life"])["results"][0]["status"] == "PASS"

    tex = project.manuscript.read_text()
    project.manuscript.write_text(tex.replace("Walkers move", "Agents move"))  # other paragraph
    assert ledger.check(project, ["half-life"])["results"][0]["status"] == "PASS"

    tex = project.manuscript.read_text()
    project.manuscript.write_text(tex.replace(r"\approx 1.39", r"\approx 1.4"))
    assert ledger.check(project, ["half-life"])["results"][0]["status"] == "STALE"

    project.manuscript.write_text(tex.replace("The total mass decays with half-life", "Mass halves after"))
    assert ledger.check(project, ["half-life"])["results"][0]["status"] == "MISSING"


def test_expected_failure_is_known(project):
    text = project.claims.read_text().replace(
        'check = "{python} checks/check_diffusion.py"',
        'check = "{python} checks/check_diffusion.py"\nexpect = "fail"')
    project.claims.write_text(text)
    r = ledger.check(project, ["diffusion-coefficient"])["results"][0]
    assert ledger.verdict(r) == "KNOWN-FAIL"


def test_unknown_claim_id(project):
    with pytest.raises(KeyError):
        ledger.check(project, ["nope"])


# ------------------------------------------------------------------ status / cli
def test_status_report_mentions_everything(project):
    ledger.check(project)
    md = report.status_report(project)
    for s in ["## Sections", "Model", "Open comments and to-dos (2)", "missing2024key", "diffusion-coefficient", "FAIL"]:
        assert s in md, s


def test_cli_claims_exit_code(project, capsys, monkeypatch):
    from claimtest.cli import main
    monkeypatch.chdir(project.root)
    with pytest.raises(SystemExit) as e:
        main(["claims", "check"])
    assert e.value.code == 1
    assert "diffusion-coefficient" in capsys.readouterr().out


def test_init_writes_both_files(tmp_path, capsys):
    from claimtest.cli import main
    import tomllib
    main(["init", str(tmp_path / "notes")])
    cfg = tmp_path / "notes" / "claimtest.toml"
    claims = tmp_path / "notes" / "claims.toml"
    assert cfg.is_file() and claims.is_file()
    assert tomllib.loads(claims.read_text()) == {}  # only comments
    assert tomllib.loads(cfg.read_text())["project"]["claims"] == "claims.toml"


def test_find_config_stays_inside_repository(tmp_path):
    from claimtest.config import ConfigError, find_config
    # another project's config next to the repository must not be found
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "claimtest.toml").write_text("[project]\nmanuscript='x.tex'\n")
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "paper").mkdir()
    with pytest.raises(ConfigError):
        find_config(repo / "paper")
    # a config one folder down inside the repository is found from anywhere in it
    (repo / "notes").mkdir()
    (repo / "notes" / "claimtest.toml").write_text("[project]\nmanuscript='x.tex'\n")
    assert find_config(repo / "paper") == repo / "notes" / "claimtest.toml"

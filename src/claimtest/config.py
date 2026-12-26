"""Project configuration: a `claimtest.toml` file that lives next to the paper.

The harness repo stays generic. Everything project-specific (paths, claim
ledger, check scripts) lives in the research repo, found by searching upward
from the current directory for `claimtest.toml`.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CONFIG_NAME = "claimtest.toml"

TEMPLATE = """\
# claimtest project configuration. Paths are relative to `root`,
# and `root` is relative to this file.
[project]
name = "my-paper"
root = "."
manuscript = "paper/main.tex"
bib = ["paper/references.bib"]
code = ["code"]
claims = "claims.toml"          # claim ledger, relative to this file
python = "python3"              # interpreter used by check commands ({python})
# LaTeX macros used for comments and to-dos; counted by `claimtest status`
comment_macros = ["todo"]
"""

CLAIMS_TEMPLATE = """\
# Claim ledger. One [[claim]] block per claim; `claimtest claims check` runs them.
#
# id        a short name
# statement the claim in one sentence
# anchor    a short piece of the manuscript paragraph the claim lives in
#           (copied from the .tex; whitespace is ignored; write \\ for one backslash)
# check     a command run from the project root; exit 0 = claim holds, 1 = it does not.
#           {python} is replaced by the interpreter set in claimtest.toml.
#           Leave it out to write a claim down before you have a test (status OPEN).
#
# Example (remove the # signs to use it):
#
# [[claim]]
# id = "diffusion-coefficient"
# statement = "Simulations use D = v0^2/(2 Dr), as in Eq. 1."
# anchor = { file = "paper/main.tex", text = "D = \\\\frac{v_0^2}{2 D_r}" }
# check = "{python} checks/check_diffusion.py"
"""


class ConfigError(RuntimeError):
    pass


@dataclass
class Project:
    config_path: Path
    name: str
    root: Path
    manuscript: Path
    bib: list[Path]
    code: list[Path]
    claims: Path
    python: str = "python3"
    comment_macros: list[str] = field(default_factory=lambda: ["todo"])
    graphics_paths: list[Path] = field(default_factory=list)

    @property
    def state_dir(self) -> Path:
        """Where results and fingerprints are kept (next to the config)."""
        return self.config_path.parent / ".claimtest"

    def rel(self, p: Path) -> str:
        try:
            return str(Path(p).resolve().relative_to(self.root))
        except ValueError:
            return str(p)


def find_config(start: Path | None = None) -> Path:
    """Find claimtest.toml: in the current folder and its parents, and one
    folder down at each level. The search stays inside the git repository
    (or, outside a repository, inside the current folder), so it never picks
    up another project's file."""
    here = (start or Path.cwd()).resolve()
    levels = [here, *here.parents]
    repo_top = next((d for d in levels if (d / ".git").exists()), None)
    levels = levels[: levels.index(repo_top) + 1] if repo_top else [here]
    for d in levels:
        cand = d / CONFIG_NAME
        if cand.is_file():
            return cand
        below = sorted(d.glob(f"*/{CONFIG_NAME}"))
        if len(below) > 1:
            names = ", ".join(str(b) for b in below)
            raise ConfigError(f"several {CONFIG_NAME} files found ({names}); choose one with -c")
        if below:
            return below[0]
    where = f"in the repository {repo_top}" if repo_top else f"in {here}"
    raise ConfigError(f"no {CONFIG_NAME} found {where}; run `claimtest init` or pass -c")


def load(path: Path | None = None) -> Project:
    cfg_path = Path(path).resolve() if path else find_config()
    data = tomllib.loads(cfg_path.read_text())
    try:
        p = data["project"]
    except KeyError as e:
        raise ConfigError(f"{cfg_path}: missing [project] table") from e
    base = cfg_path.parent
    root = (base / p.get("root", ".")).resolve()
    if "manuscript" not in p:
        raise ConfigError(f"{cfg_path}: [project].manuscript is required")

    def paths(key: str) -> list[Path]:
        v = p.get(key, [])
        v = [v] if isinstance(v, str) else v
        return [(root / x).resolve() for x in v]

    return Project(
        config_path=cfg_path,
        name=p.get("name", root.name),
        root=root,
        manuscript=(root / p["manuscript"]).resolve(),
        bib=paths("bib"),
        code=paths("code"),
        claims=(base / p.get("claims", "claims.toml")).resolve(),
        python=p.get("python", "python3"),
        comment_macros=list(p.get("comment_macros", ["todo"])),
        graphics_paths=paths("graphics"),
    )

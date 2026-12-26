"""Code-decay audit for research code (scripts, notebooks).

Research code decays in typical ways: copies of a script that drift apart,
backup files, very long notebooks, and the same physical constant defined
differently in two places. The last one is the most dangerous: the paper
can then match one copy and not the other.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

JUNK = re.compile(r"(~$|\.swp$|\.bak$|\.orig$| \(\d+\)\.|-old\.|_old\.|-copy\.|\.pyc$)")
SKIP_DIRS = {".git", "__pycache__", ".ipynb_checkpoints", "node_modules", ".venv", "venv", ".claimtest", "doc_dedalus3"}
CODE_EXT = {".py", ".ipynb", ".m", ".jl", ".nb", ".cpp", ".cc", ".h", ".c", ".sh"}


@dataclass
class Definition:
    name: str
    expr: str
    file: Path
    line: int


@dataclass
class DecayReport:
    files: list[Path] = field(default_factory=list)
    junk: list[Path] = field(default_factory=list)
    checkpoints: list[Path] = field(default_factory=list)
    identical: list[list[Path]] = field(default_factory=list)
    long_files: list[tuple[Path, int]] = field(default_factory=list)
    divergent: dict[str, list[Definition]] = field(default_factory=dict)
    dup_functions: dict[str, list[tuple[Path, int]]] = field(default_factory=dict)
    parse_errors: list[Path] = field(default_factory=list)


def _walk(roots: list[Path]):
    for root in roots:
        if root.is_file():
            yield root
            continue
        for p in sorted(root.rglob("*")):
            parts = set(p.relative_to(root).parts[:-1])
            if parts & SKIP_DIRS:
                if ".ipynb_checkpoints" in parts and p.is_file():
                    yield p
                continue
            if p.is_file():
                yield p


def _sources(p: Path) -> list[tuple[str, int]]:
    """(code, line offset) chunks. Notebook cells are numbered by cell."""
    if p.suffix == ".py":
        return [(p.read_text(errors="replace"), 0)]
    if p.suffix == ".ipynb":
        try:
            nb = json.loads(p.read_text(errors="replace"))
        except ValueError:
            return []
        out = []
        for i, c in enumerate(nb.get("cells", [])):
            if c.get("cell_type") == "code":
                src = "".join(c.get("source", []))
                src = "\n".join("" if l.lstrip().startswith(("%", "!")) else l for l in src.split("\n"))
                out.append((src, i))
        return out
    return []


def _is_formula(node: ast.AST) -> bool:
    """Arithmetic of names and numbers only, with at least one operator and name."""
    has_op = has_name = False
    for n in ast.walk(node):
        if isinstance(n, (ast.BinOp, ast.UnaryOp)):
            has_op = True
        elif isinstance(n, ast.Name):
            has_name = True
        elif isinstance(n, (ast.Constant, ast.operator, ast.unaryop, ast.Load, ast.expr_context)):
            pass
        elif isinstance(n, ast.Attribute):
            return False
        elif isinstance(n, (ast.Call, ast.Subscript, ast.List, ast.Tuple, ast.Dict, ast.Compare, ast.BoolOp, ast.IfExp, ast.Lambda)):
            return False
    return has_op and has_name


def _norm(expr: ast.AST) -> str:
    s = ast.unparse(expr)
    s = re.sub(r"(\d+)\.(?!\d)", r"\1", s)  # 2. -> 2
    s = re.sub(r"(\d+)\.0\b", r"\1", s)
    return s.replace(" ", "")


def audit(roots: list[Path], long_lines: int = 400) -> DecayReport:
    rep = DecayReport()
    hashes: dict[str, list[Path]] = {}
    defs: dict[str, list[Definition]] = {}
    funcs: dict[str, list[tuple[Path, int]]] = {}
    for p in _walk(roots):
        if ".ipynb_checkpoints" in p.parts:
            rep.checkpoints.append(p)
            continue
        if JUNK.search(p.name):
            rep.junk.append(p)
        if p.suffix not in CODE_EXT:
            continue
        rep.files.append(p)
        data = p.read_bytes()
        if data.strip():
            hashes.setdefault(hashlib.sha1(data).hexdigest(), []).append(p)
        if p.suffix == ".py":
            n = data.count(b"\n")
            if n > long_lines:
                rep.long_files.append((p, n))
        for src, off in _sources(p):
            try:
                tree = ast.parse(src)
            except SyntaxError:
                if p.suffix == ".py":
                    rep.parse_errors.append(p)
                continue
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    if _is_formula(node.value):
                        name = node.targets[0].id
                        line = node.lineno if p.suffix == ".py" else off + 1
                        defs.setdefault(name, []).append(Definition(name, _norm(node.value), p, line))
                elif isinstance(node, ast.FunctionDef):
                    funcs.setdefault(node.name, []).append((p, node.lineno if p.suffix == ".py" else off + 1))
    rep.identical = [ps for ps in hashes.values() if len(ps) > 1]
    for name, ds in defs.items():
        exprs = {d.expr for d in ds}
        files = {d.file for d in ds}
        if len(exprs) > 1 and len(files) > 1:
            rep.divergent[name] = ds
    rep.dup_functions = {n: v for n, v in funcs.items() if len({f for f, _ in v}) > 1 and not n.startswith("_") and n != "main"}
    return rep

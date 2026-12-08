"""AST import-firewall tests proving `hms_readonly` and `document_management` have zero AI coupling."""
from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _collect_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append(node.module)
    return found


def test_core_modules_never_import_ai_understanding() -> None:
    for rel_dir in ("shared", "features/hms_readonly", "features/document_management"):
        for py_file in (REPO_ROOT / rel_dir).rglob("*.py"):
            imps = _collect_imports(py_file)
            for imp in imps:
                assert "ai_understanding" not in imp, (
                    f"Core module {py_file.relative_to(REPO_ROOT)} illegally imports {imp}"
                )


def test_hms_and_documents_do_not_cross_import_each_other() -> None:
    for py_file in (REPO_ROOT / "features/hms_readonly").rglob("*.py"):
        for imp in _collect_imports(py_file):
            assert "document_management" not in imp
    for py_file in (REPO_ROOT / "features/document_management").rglob("*.py"):
        for imp in _collect_imports(py_file):
            assert "hms_readonly" not in imp

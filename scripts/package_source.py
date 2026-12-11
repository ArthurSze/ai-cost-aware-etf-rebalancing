"""package_source.py — Build dist/4000H_final_source.zip (Stage C4, Workstream H).

A GitHub-ready source package of the project. Excluded: .git, .venv, all
__pycache__ / *.pyc, .pytest_cache, dist/, the duplicated C2_doc/ + C2_doc.zip
(kept on disk; flagged in the C4 report), QA temp files, data/uploads, and
anything matching the secrets rules (*.env, "Github Token.txt", *.log).

Run:
  .venv\\Scripts\\python scripts\\package_source.py
Output:
  dist/4000H_final_source.zip
"""
from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "4000H_final_source.zip"

EXCLUDE_DIRS = {
    ".git", ".venv", "__pycache__", ".pytest_cache", "dist", "C2_doc",
    "uploads", ".idea", ".vscode",
}
EXCLUDE_FILES = {
    "C2_doc.zip",
}
EXCLUDE_SUFFIXES = (".pyc", ".log")
EXCLUDE_PREFIXES = ("reports/_qa_", "scripts/_qa_", "scripts/_inspect_c1.py",
                    "scripts/_verify_zip.py", "scripts/_scratch_designwin.py")


def _excluded(rel: str, is_dir: bool) -> bool:
    parts = rel.split("/")
    if is_dir and parts[0] in EXCLUDE_DIRS:
        return True
    if not is_dir:
        if parts[0] in EXCLUDE_DIRS:
            return True
        if parts[-1] in EXCLUDE_FILES:
            return True
        if parts[-1].endswith(EXCLUDE_SUFFIXES):
            return True
        for pre in EXCLUDE_PREFIXES:
            if rel.startswith(pre):
                return True
        low = parts[-1].lower()
        if low == "github token.txt" or low.endswith(".env"):
            return True
    return False


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    n_files = 0
    with zipfile.ZipFile(str(OUT), "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            rel = path.relative_to(ROOT).as_posix()
            if _excluded(rel, path.is_dir()):
                continue
            if path.is_file():
                zf.write(str(path), arcname=rel)
                n_files += 1
    size = OUT.stat().st_size
    print(f"WROTE {OUT} ({n_files} files, {size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

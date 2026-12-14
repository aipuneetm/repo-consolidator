"""Smoke test: pack a real, cloned repository and check the code is in the packed file.

Usage:  python tests/smoke_real_repo.py <path to a cloned repo> <output folder>
Used by GitHub Actions on Windows and Linux with a public Java project.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from consolidator import packer  # noqa: E402
from consolidator.settings import DEFAULT_SETTINGS  # noqa: E402


def main(repo_dir, out_dir):
    repo_dir = Path(repo_dir)
    settings = dict(DEFAULT_SETTINGS, packed_folder=out_dir)
    result = packer.pack_repo(repo_dir, f"TEST/{repo_dir.name}", repo_dir.name, settings)
    print(result.message)
    text = Path(result.output_file).read_text(encoding="utf-8")
    print("----- first 40 lines of the packed file -----")
    print("\n".join(text.splitlines()[:40]))

    assert result.ok, result.message
    assert result.file_count > 20, "expected more files"
    assert result.line_count > 1000, "expected more lines of code"
    # every packed .java file's first real line must appear in the pack
    java_files = [p for p in repo_dir.rglob("*.java") if "target" not in p.parts]
    for path in java_files:
        first = next((l for l in path.read_text(encoding="utf-8").splitlines() if l.strip()), "")
        assert first in text, f"content of {path} missing"
    print(f"OK: checked content of {len(java_files)} .java files")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

"""Smoke test: make a routes pack of a real Apache Camel repo and sanity-check it.

Usage:  python tests/smoke_camel_routes.py <path to cloned camel-examples> <output folder>
Used by GitHub Actions on Windows and Linux.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from consolidator import packer, routes  # noqa: E402
from consolidator.settings import DEFAULT_SETTINGS  # noqa: E402


def main(repo_dir, out_dir):
    repo_dir = Path(repo_dir)
    settings = dict(DEFAULT_SETTINGS, packed_folder=out_dir)
    full = packer.pack_repo(repo_dir, "TEST", repo_dir.name, settings)
    result = routes.pack_routes(repo_dir, "TEST", repo_dir.name, settings)
    print(full.message)
    print(result.message)
    text = Path(result.output_file).read_text(encoding="utf-8")
    blocks = []
    for part in text.split("\n" + packer.SEPARATOR + "\nFILE: ")[1:]:
        header, rest = part.split("\n", 1)
        reason_line, rest = rest.split("\n", 1)
        path = header.split("   (")[0]
        content = rest.split(f" END OF FILE: {path} ")[0]
        blocks.append((path, reason_line[len("matched: "):], content))
    print(f"{len(blocks)} route files; first 10:")
    for path, reason, _ in blocks[:10]:
        print(f"  {path}  [{reason}]")

    assert full.ok and result.ok
    assert len(blocks) == result.file_count > 50, "expected many Camel route files"
    assert result.file_count < full.file_count / 2, "routes pack should be much smaller than the full pack"
    for path, reason, content in blocks:
        assert path.endswith((".java", ".xml", ".yaml", ".yml")) or reason.startswith("in folder "), path
        assert "/src/test/" not in path, path
    # Nearly all Java files picked should define routes in configure(); a few
    # route-related helpers (route configurations, classes that add routes) are fine.
    java = [content for path, _, content in blocks if path.endswith(".java")]
    with_configure = sum("configure(" in c for c in java)
    print(f"{with_configure} of {len(java)} Java files define configure()")
    assert with_configure >= 0.9 * len(java)
    assert (Path(out_dir) / "TEST").is_dir()
    assert Path(full.output_file).exists(), "full pack must not be removed by the routes pack"
    print("OK")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

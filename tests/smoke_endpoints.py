"""Smoke test: make an endpoints pack of real Apache Camel components and check it.

Usage:  python tests/smoke_endpoints.py <path to a sparse camel checkout> <output folder>
Used by GitHub Actions on Windows and Linux.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from consolidator import endpoints  # noqa: E402
from consolidator.settings import DEFAULT_SETTINGS  # noqa: E402


def main(repo_dir, out_dir):
    repo_dir = Path(repo_dir)
    settings = dict(DEFAULT_SETTINGS, packed_folder=out_dir)
    result = endpoints.pack_endpoints(repo_dir, "SPL", repo_dir.name, settings)
    print(result.message)
    text = Path(result.output_file).read_text(encoding="utf-8")
    start = text.index("# ENDPOINT LIST (")
    print(text[start:start + 1500])

    expected = sorted(p.name for p in repo_dir.rglob("*Endpoint.java") if "test" not in p.parts)
    assert result.ok and result.file_count == len(expected) > 5, (result.file_count, expected)
    classes = re.findall(r"^  class: (\S+)$", text, re.M)
    assert sorted(c + ".java" for c in classes) == expected, classes
    assert '  uri: jms:destinationType:destinationName' in text
    assert 'scheme = "kafka"' in text
    print("OK")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

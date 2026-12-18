"""
Endpoints pack: a third file per repo with only the *Endpoint.java files,
plus an ENDPOINT LIST at the top that summarises what each file exposes.

Output file:  <packed_folder>/<PROJECT>/<repo>-endpoints-<YYYYMMDD-HHMMSS>.txt
The full pack (-all-) and the routes pack (-routes-) are not changed.

Which files:
    * the file name matches one of settings["endpoint_file_patterns"]
      (default "*Endpoint.java"; upper/lower case does not matter)
    * the file is not in a skipped folder (settings["excluded_dirs"])
    * the file is not test code (folders 'test'/'tests'), when
      settings["route_skip_tests"] is true (same setting as the routes pack)

The ENDPOINT LIST at the top has one entry per file:

    SPL/orders-service/src/main/java/com/acme/OrderEndpoint.java
      class: OrderEndpoint
      @Endpoint
      @PayloadRoot(namespace = NAMESPACE, localPart = "GetOrderRequest")
      uri: jms:queue:orders

It shows the class name, the annotations that define an endpoint (Spring WS,
Camel, JAX-WS, JAX-RS, Spring MVC) with their values, and URI-like text
constants ("jms:...", "cxf:...", "http://..."). The full source of every
file follows below the list, like in the other packs.
"""

import fnmatch
import re
from datetime import datetime
from pathlib import Path

from consolidator import packer
from consolidator.routes import is_test_path

KIND = "endpoints"

DEFAULT_ENDPOINT_FILE_PATTERNS = ["*Endpoint.java"]

# Annotations that describe an endpoint, shown in the ENDPOINT LIST.
ENDPOINT_ANNOTATIONS = [
    # Spring Web Services
    "Endpoint", "PayloadRoot", "SoapAction", "Action", "Namespace",
    # Apache Camel components
    "UriEndpoint",
    # JAX-WS
    "WebService", "WebServiceProvider", "WebMethod", "SOAPBinding",
    # JAX-RS
    "Path", "GET", "POST", "PUT", "DELETE", "PATCH", "Produces", "Consumes",
    # Spring MVC
    "RestController", "Controller", "RequestMapping", "GetMapping", "PostMapping",
    "PutMapping", "DeleteMapping", "PatchMapping",
]

_ANNOTATION = re.compile(
    r"@(" + "|".join(ENDPOINT_ANNOTATIONS) + r")\b(\s*\((?:[^()]|\([^()]*\))*\))?"
)
# A class declaration at the start of a line, e.g. "public abstract class JmsEndpoint".
# Words like "class" inside comments or text constants are not matched.
_CLASS = re.compile(
    r"^[ \t]*(?:@\w+(?:\([^()\n]*\))?\s+)*"  # annotations on the same line, e.g. "@Endpoint public class X"
    r"(?:(?:public|protected|private|abstract|final|static|sealed|non-sealed|strictfp)\s+)*"
    r"(?:class|interface|enum|record)\s+([A-Za-z_]\w*)",
    re.M,
)
# "scheme:rest" text constants, e.g. "jms:queue:orders", "cxf:bean:x", "http://host/x"
_URI = re.compile(r'"([a-zA-Z][a-zA-Z0-9+.-]*:[^"\s]+)"')
MAX_URIS_PER_FILE = 15


def is_endpoint_file(rel_path, patterns):
    """True if the file name matches one of the patterns (case-insensitive)."""
    name = rel_path.rsplit("/", 1)[-1].lower()
    return any(fnmatch.fnmatch(name, p.lower()) for p in patterns)


# A Java string or char literal (kept), or a comment (removed). Strings are
# matched first so that "http://host" is not mistaken for a // comment.
_STRING_OR_COMMENT = re.compile(
    r'("(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|/\*.*?\*/|//[^\n]*', re.S
)


def _strip_comments(java):
    """Remove // and /* */ comments, keeping string literals intact."""
    return _STRING_OR_COMMENT.sub(lambda m: m.group(1) or "", java)


def extract_endpoint_info(content):
    """Summary of one endpoint file.

    Returns a dict: {"class": "OrderEndpoint", "annotations": [...], "uris": [...]}.
    """
    code = _strip_comments(content)
    match = _CLASS.search(code)
    annotations = []
    for m in _ANNOTATION.finditer(code):
        text = " ".join(m.group(0).split())  # one line, single spaces
        if text not in annotations:
            annotations.append(text)
    uris = []
    for m in _URI.finditer(code):
        if m.group(1) not in uris:
            uris.append(m.group(1))
    return {
        "class": match.group(1) if match else "",
        "annotations": annotations,
        "uris": uris[:MAX_URIS_PER_FILE],
        "more_uris": max(0, len(uris) - MAX_URIS_PER_FILE),
    }


def render_endpoint_list(entries):
    """The ENDPOINT LIST section. entries: [(display_path, info), ...]."""
    lines = [packer.BANNER, f"# ENDPOINT LIST ({len(entries)} files)", packer.BANNER]
    for path, info in entries:
        lines.append(path)
        if info["class"]:
            lines.append(f"  class: {info['class']}")
        for a in info["annotations"]:
            lines.append(f"  {a}")
        for u in info["uris"]:
            lines.append(f"  uri: {u}")
        if info["more_uris"]:
            lines.append(f"  ... {info['more_uris']} more uri(s) in the file")
        lines.append("")
    lines.append("")
    return "\n".join(lines)


def render_endpoints_header(repo_key, branch, commit, packed_at, file_count, line_count):
    lines = [
        packer.BANNER,
        f"# ENDPOINT FILES OF REPOSITORY: {repo_key}",
        f"# Branch: {branch}   Commit: {commit or 'unknown'}",
        f"# Packed at: {packed_at:%Y-%m-%d %H:%M:%S}   Files: {file_count}   Lines: {line_count}",
        "# This file holds only the *Endpoint.java files of the repo. First comes the",
        "# endpoint list (class, endpoint annotations and URIs of each file), then the",
        '# full source of each file, starting with "FILE: <full path>" and ending with',
        '# "END OF FILE: <full path>". The complete code of the repo is in the separate',
        f"# file {repo_key.split('/')[-1]}-all-<datetime>.txt.",
        packer.BANNER,
        "",
        "",
    ]
    return "\n".join(lines)


def pack_endpoints(repo_dir, project, repo_name, settings, commit="", now=None):
    """Write <packed_folder>/<PROJECT>/<repo>-endpoints-<datetime>.txt. Returns a packer.PackResult."""
    repo_dir = Path(repo_dir)
    repo_key = f"{project}/{repo_name}"
    if not repo_dir.is_dir():
        return packer.PackResult(False, f"Repo folder not found: {repo_dir}. Clone it first.")

    now = now or datetime.now()
    patterns = settings.get("endpoint_file_patterns", DEFAULT_ENDPOINT_FILE_PATTERNS)
    skip_tests = settings.get("route_skip_tests", True)
    # Look at every file type the patterns can match (e.g. ".java").
    extensions = sorted({packer.file_extension(p.replace("*", "x")) for p in patterns} - {""})

    entries, blocks, skipped = [], [], []
    total_lines = 0
    for rel in packer.collect_files(repo_dir, extensions, settings["excluded_dirs"]):
        if not is_endpoint_file(rel, patterns) or (skip_tests and is_test_path(rel)):
            continue
        display_path = f"{repo_name}/{rel}"
        try:
            content = packer.read_text_file(repo_dir / rel)
        except OSError as exc:
            skipped.append((display_path, f"could not read: {exc}"))
            continue
        if content is None:
            continue  # binary
        total_lines += packer.count_lines(content)
        entries.append((display_path, extract_endpoint_info(content)))
        blocks.append(packer.render_file_block(display_path, content))

    if not entries:
        return packer.PackResult(
            True,
            f"No endpoint files ({', '.join(patterns)}) found, so no endpoints file was written.",
            skipped=skipped,
        )

    out_dir = packer.project_pack_folder(settings, project)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / packer.packed_file_name(repo_name, now, KIND)
    with open(packer.windows_long_path(out_file), "w", encoding="utf-8", newline="\n") as f:
        f.write(render_endpoints_header(repo_key, settings["branch"], commit, now, len(entries), total_lines))
        f.write(render_endpoint_list(entries))
        for block in blocks:
            f.write(block)

    size_kb = out_file.stat().st_size / 1024
    message = (f"Packed {len(entries)} endpoint files, {total_lines:,} lines, "
               f"into {out_file.name} ({size_kb:,.0f} KB)")
    if skipped:
        message += f"; skipped {len(skipped)}"
    if settings.get("replace_old_packs", True):
        removed, errors = packer.remove_old_packs(out_dir, repo_name, out_file, KIND)
        if removed:
            message += f"; replaced {len(removed)} older endpoints file(s)"
        if errors:
            message += "; " + "; ".join(errors)
    return packer.PackResult(True, message, str(out_file), len(entries), skipped, total_lines)

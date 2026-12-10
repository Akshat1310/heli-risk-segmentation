"""Render docs/decision_memo.md to docs/decision_memo.pdf.

Markdown -> HTML with mistune (already installed as a Jupyter dependency), then
HTML -> PDF with Microsoft Edge in headless mode (present on every Windows 11 machine).
No numbers are computed here: the memo text is the single source, the PDF is a print of it.

Run: python -m heli memo-pdf
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import mistune

from heli.config import REPO_ROOT

MEMO_MD = REPO_ROOT / "docs" / "decision_memo.md"
MEMO_PDF = REPO_ROOT / "docs" / "decision_memo.pdf"

EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]

# A4, compact type so the memo fits on two pages
CSS = """
@page { size: A4; margin: 14mm 15mm; }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 9.6pt; line-height: 1.32;
       color: #1a1a1a; }
h1 { font-size: 15pt; margin: 0 0 4pt 0; color: #0b3d63; }
h2 { font-size: 11.5pt; margin: 9pt 0 3pt 0; color: #0b3d63;
     border-bottom: 1px solid #c8d3dc; padding-bottom: 1pt; }
p, li { margin: 2.5pt 0; }
ol, ul { margin: 2pt 0; padding-left: 16pt; }
table { border-collapse: collapse; margin: 4pt 0; font-size: 8.8pt; }
th, td { border: 1px solid #c8d3dc; padding: 1.5pt 5pt; text-align: left; }
th { background: #eef3f7; }
blockquote { margin: 5pt 0; padding: 3pt 8pt; background: #fff6e5;
             border-left: 3px solid #e08a00; }
code { font-family: Consolas, monospace; font-size: 8.6pt; }
"""


def find_edge() -> Path | None:
    for p in EDGE_CANDIDATES:
        if p.exists():
            return p
    found = shutil.which("msedge")
    return Path(found) if found else None


def to_html(markdown_text: str) -> str:
    body = mistune.html(markdown_text)
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>Decision memo</title><style>{CSS}</style></head><body>{body}</body></html>"
    )


def _wait_for_file(path: Path, timeout_s: float = 60.0) -> bool:
    """True once `path` exists and its size has stopped changing."""
    last_size = -1
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if path.exists():
            size = path.stat().st_size
            if size > 0 and size == last_size:
                return True
            last_size = size
        time.sleep(0.5)
    return False


def run() -> int:
    edge = find_edge()
    if edge is None:
        print("Microsoft Edge not found; cannot print the PDF.")
        return 1
    html = to_html(MEMO_MD.read_text("utf-8"))
    MEMO_PDF.unlink(missing_ok=True)  # so a stale file is never mistaken for the new one
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "memo.html"
        html_path.write_text(html, "utf-8")
        subprocess.run(
            [
                str(edge),
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--user-data-dir={Path(tmp) / 'edge-profile'}",
                f"--print-to-pdf={MEMO_PDF}",
                html_path.as_uri(),
            ],
            check=True,
            timeout=120,
            capture_output=True,
        )
        # msedge.exe can return before its browser process has written the file, so wait
        # (inside the `with`, so the HTML and profile still exist) until the PDF is complete.
        if not _wait_for_file(MEMO_PDF):
            print("Edge did not write the PDF within 60 s.")
            return 1
    print(f"OK: {MEMO_PDF.relative_to(REPO_ROOT)}")
    return 0

"""Syntax-check inline script blocks from static HTML using Node's parser."""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
HTML_FILES = list(ROOT.glob("*.html"))
PATTERN = re.compile(r"<script\\b(?![^>]*\\bsrc=)[^>]*>(.*?)</script>", re.I | re.S)

def main():
    checked = 0
    with tempfile.TemporaryDirectory() as temp:
        for html in HTML_FILES:
            for index, script in enumerate(PATTERN.findall(html.read_text(encoding="utf-8"))):
                if not script.strip():
                    continue
                path = Path(temp) / f"{html.stem}-{index}.js"
                path.write_text(script, encoding="utf-8")
                result = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
                if result.returncode:
                    print(f"Inline JavaScript error in {html.name} script #{index + 1}:")
                    print(result.stderr)
                    return result.returncode
                checked += 1
    print(f"Checked {checked} inline script block(s) in {len(HTML_FILES)} HTML files.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

"""Pack the dist-single build and a data file into one standalone HTML file.

Usage: python scripts/make_single_html.py <data.json> <out.html>
"""
import json, re, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent / "dist-single"
data = json.loads(Path(sys.argv[1]).read_text())
data.pop("downloads", None)  # media files are not embedded
html = (root / "index.html").read_text()

def inline_js(m):
    js = (root / m.group(1).lstrip("./")).read_text().replace("</script", "<\\/script")
    return f'<script type="module">{js}</script>'

def inline_css(m):
    return f"<style>{(root / m.group(1).lstrip('./')).read_text()}</style>"

html = re.sub(r'<script type="module" crossorigin src="([^"]+)"></script>', inline_js, html)
html = re.sub(r'<link rel="stylesheet" crossorigin href="([^"]+)">', inline_css, html)
payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
html = html.replace("<head>", f"<head>\n<script>window.__DASHBOARD_DATA__={payload};</script>", 1)
Path(sys.argv[2]).write_text(html)
print(sys.argv[2], len(html))

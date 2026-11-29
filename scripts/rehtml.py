"""Front-end-only re-render (~1 s): rebuild out/<repo>/index.html from the payload already embedded in it, with this
checkout's frontend/ (CSS, JS, template). No analysis, no LLM. usage: uv run python scripts/rehtml.py artemis [keycloak n8n]"""
import json
import sys
from pathlib import Path

from repojudge.report.render import metro_payload, render_html

for repo in sys.argv[1:] or ["artemis", "keycloak", "n8n"]:
    f = Path("out") / repo / "index.html"
    line = next(l for l in f.read_text().split("\n") if l.startswith("const D = "))
    payload = json.loads(line[len("const D = "):].rstrip().rstrip(";"))
    payload["metro"] = metro_payload(payload["dom"])  # map geometry follows this checkout's metro.py
    jf = f.with_name("judge.json")   # `repojudge drift-judge` writes judge.json after the page was built
    dj = json.loads(jf.read_text()).get("drift_judgment") if jf.exists() and payload.get("judge") else None
    if dj:
        payload["judge"]["drift_judgment"] = dj
    f.write_text(render_html(payload))
    print("rehtml", repo, f.stat().st_size)

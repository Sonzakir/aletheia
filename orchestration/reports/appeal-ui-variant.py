"""Re-render a built index.html with the current static/ files; optionally add the backend's new fields (handcrafted, for UI testing only)."""
import json, re, sys
from pathlib import Path
from repojudge.report.render import render_html

src, dst, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
html = src.read_text()
D = json.loads(re.search(r"const D = (\{.*?\});\n", html, re.S).group(1))
J = D["judge"]
if mode == "new":
    by = {f["id"]: f for f in J["findings"]}
    for i, f in enumerate(J["findings"][:150]):   # HANDCRAFTED what_if values (backend branch not merged)
        f["what_if"] = dict(action=f"move {f['title'].split(':')[0]} behind its module's api", effect=f"{2 + i % 4} cross-module import lines go away",
                            rank_after=f["position"] + 10 + i, computed_by="tool")
    applied = J["findings"].pop(7)               # pretend the reader appealed this one on the previous run
    applied["reason"] = "appealed: deliberate decision: kept as a facade on purpose"
    applied["appeal"] = dict(by="Soner", at="2026-11-28T10:00:00Z")
    J["appeals"].insert(0, applied)
    J["appeal_stats"] = dict(shown=40, appealed=1, rate=0.025)
dst.parent.mkdir(parents=True, exist_ok=True)
dst.write_text(render_html(D))
print(dst, J["hash"])
if len(sys.argv) > 4:   # scenario script for screenshots only (scratch, not shipped): runs after boot()
    script = Path(sys.argv[4]).read_text()
    out = dst.read_text().replace("\nboot();", "\nboot();\n" + script, 1)
    dst.write_text(out)

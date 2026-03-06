#!/usr/bin/env python3
import json, os, html
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

OUTPUTS_DIR = Path(os.environ.get("OUTPUTS_DIR", "./outputs/accounts"))
PORT = 8080

def load_accounts():
    if not OUTPUTS_DIR.exists():
        return []
    accounts = []
    for d in sorted(OUTPUTS_DIR.iterdir()):
        if not d.is_dir() or d.name == "logs":
            continue
        a = {"id": d.name, "v1_memo": None, "v2_memo": None, "changelog": None}
        for ver in ["v1", "v2"]:
            mp = d / ver / "account_memo.json"
            if mp.exists():
                a[ver + "_memo"] = json.loads(mp.read_text())
        cp = d / "v2" / "changelog.json"
        if cp.exists():
            a["changelog"] = json.loads(cp.read_text())
        accounts.append(a)
    return accounts

def render_page(accounts):
    sidebar = ""
    for a in accounts:
        status = "✅" if a["v2_memo"] else "🔵"
        aid = a["id"]
        sidebar += f'<a href="#{aid}" class="al">{status} {aid}</a>'

    blocks = ""
    for a in accounts:
        aid = a["id"]
        memo = a["v2_memo"] or a["v1_memo"] or {}
        company = memo.get("company_name") or aid
        ver = "v2 complete" if a["v2_memo"] else "v1 demo"
        
        rows = ""
        for k, v in memo.items():
            if k.startswith("_"):
                continue
            val = html.escape(str(v))
            rows += f"<tr><td class='k'>{html.escape(k)}</td><td>{val}</td></tr>"
        
        changes = ""
        if a["changelog"]:
            cl = a["changelog"]
            diff = cl.get("memo_diff", {})
            changed = diff.get("changed", {})
            if changed:
                changes += "<h4>🔄 Changes</h4><ul>"
                for field, ch in changed.items():
                    changes += f"<li><b>{html.escape(field)}</b>: {html.escape(str(ch['from']))} → {html.escape(str(ch['to']))}</li>"
                changes += "</ul>"
            added = diff.get("added", {})
            if added:
                changes += "<h4>✅ Added</h4><ul>"
                for k, v in added.items():
                    changes += f"<li><b>{html.escape(k)}</b>: {html.escape(str(v))}</li>"
                changes += "</ul>"
        
        blocks += f"""
        <section id="{aid}" style="margin-bottom:48px">
            <h2>{html.escape(company)} <span class="badge">{ver}</span></h2>
            <code>{aid}</code>
            <table class="dt"><tbody>{rows}</tbody></table>
            <div class="cl">{changes}</div>
            <hr>
        </section>"""

    total = len(accounts)
    done = sum(1 for a in accounts if a["v2_memo"])
    
    return f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8">
<title>Clara Answers Dashboard</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,sans-serif;background:#f4f6fa;color:#222}}
.layout{{display:flex;min-height:100vh}}
.sidebar{{width:220px;background:#1a1d2e;padding:20px 12px;position:sticky;top:0;height:100vh;overflow-y:auto}}
.sidebar h1{{color:#fff;font-size:13px;text-transform:uppercase;margin-bottom:16px}}
.al{{display:block;color:#9ca3c8;text-decoration:none;padding:5px 8px;border-radius:4px;font-size:12px;margin-bottom:2px}}
.al:hover{{background:#2d3050;color:#fff}}
.main{{flex:1;padding:32px;max-width:960px}}
.stats{{display:flex;gap:16px;margin-bottom:32px}}
.sc{{background:#fff;border-radius:8px;padding:16px 24px;box-shadow:0 1px 4px rgba(0,0,0,.08)}}
.sc .n{{font-size:32px;font-weight:700;color:#4f46e5}}
.sc .l{{font-size:13px;color:#666}}
h2{{font-size:18px;margin-bottom:4px}}
code{{background:#f0f0f0;padding:2px 8px;border-radius:4px;font-size:12px;color:#666}}
.badge{{font-size:11px;padding:2px 8px;border-radius:12px;background:#dcfce7;color:#15803d;font-weight:600}}
.dt{{width:100%;border-collapse:collapse;font-size:13px;margin:12px 0;background:#fff;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.08)}}
.dt td{{padding:6px 10px;border-bottom:1px solid #f0f0f0;vertical-align:top}}
.dt td.k{{width:35%;font-weight:600;color:#555}}
.cl{{background:#fff;border-radius:8px;padding:16px;margin-bottom:16px;box-shadow:0 1px 4px rgba(0,0,0,.08)}}
.cl h4{{font-size:13px;margin:8px 0 4px;color:#555}}
.cl ul{{padding-left:20px;font-size:13px}}
hr{{border:none;border-top:1px solid #e5e7eb;margin:24px 0}}
</style></head>
<body><div class="layout">
<nav class="sidebar">
<h1>Clara Answers</h1>
{sidebar}
</nav>
<main class="main">
<div class="stats">
<div class="sc"><div class="n">{total}</div><div class="l">Total Accounts</div></div>
<div class="sc"><div class="n">{done}</div><div class="l">v2 Complete</div></div>
<div class="sc"><div class="n">{total-done}</div><div class="l">v1 Only</div></div>
</div>
{blocks}
</main></div></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        page = render_page(load_accounts())
        body = page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    print(f"Clara Dashboard → http://localhost:{PORT}")
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

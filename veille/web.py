"""Interface web locale de consultation (stdlib uniquement).

Sert un tableau de bord : alertes récentes, historique par concurrent,
contenu des instantanés, rapports générés, et bouton de scan manuel.
"""

import html
import json
import os
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import load_config, load_keywords
from .collectors import run_collection
from .report import write_report
from .storage import Store

PAGE = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Veille concurrentielle</title>
<style>
  :root { --bg:#f4f5f7; --card:#fff; --ink:#1a2233; --muted:#6b7280;
          --accent:#2563eb; --danger:#dc2626; --warn:#d97706; --ok:#16a34a; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,-apple-system,"Segoe UI",sans-serif;
         background:var(--bg); color:var(--ink); }
  header { background:#111827; color:#fff; padding:16px 24px;
           display:flex; flex-wrap:wrap; gap:12px; align-items:center; }
  header h1 { font-size:1.15rem; margin:0; flex:1; }
  header a { color:#c7d2fe; text-decoration:none; font-size:.9rem; margin-left:14px; }
  header a:hover { color:#fff; }
  main { max-width:1100px; margin:24px auto; padding:0 16px; }
  .stats { display:flex; gap:14px; flex-wrap:wrap; margin-bottom:20px; }
  .stat { background:var(--card); border-radius:10px; padding:14px 20px;
          flex:1; min-width:150px; box-shadow:0 1px 3px rgba(0,0,0,.08); }
  .stat b { font-size:1.6rem; display:block; }
  .stat span { color:var(--muted); font-size:.85rem; }
  .card { background:var(--card); border-radius:10px; padding:18px 20px;
          box-shadow:0 1px 3px rgba(0,0,0,.08); margin-bottom:20px; }
  .card h2 { margin:0 0 12px; font-size:1rem; }
  table { border-collapse:collapse; width:100%; font-size:.9rem; }
  th, td { text-align:left; padding:8px 10px; border-bottom:1px solid #e5e7eb;
           vertical-align:top; }
  th { color:var(--muted); font-weight:600; font-size:.8rem; text-transform:uppercase; }
  .badge { display:inline-block; padding:2px 8px; border-radius:999px;
           font-size:.75rem; font-weight:600; }
  .b-page_changed, .b-pricing_changed { background:#fee2e2; color:var(--danger); }
  .b-new_item { background:#dbeafe; color:var(--accent); }
  .b-keyword { background:#fef3c7; color:var(--warn); }
  .b-error { background:#e5e7eb; color:#374151; }
  form.inline { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
  select, button { font:inherit; padding:6px 12px; border-radius:8px;
                   border:1px solid #d1d5db; background:#fff; }
  button { cursor:pointer; background:var(--accent); color:#fff; border:none; }
  button:disabled { opacity:.5; cursor:wait; }
  .url { color:var(--muted); font-size:.8rem; word-break:break-all; }
  pre { white-space:pre-wrap; word-break:break-word; background:#f9fafb;
        padding:12px; border-radius:8px; font-size:.8rem; }
  .muted { color:var(--muted); }
  .flash { background:#ecfdf5; color:var(--ok); border-radius:8px;
           padding:10px 14px; margin-bottom:16px; display:none; }
  nav.tabs { display:flex; gap:0; margin-bottom:20px; border-bottom:2px solid #e5e7eb; }
  nav.tabs a { padding:10px 18px; text-decoration:none; color:var(--muted);
               font-weight:600; font-size:.9rem; border-bottom:2px solid transparent;
               margin-bottom:-2px; }
  nav.tabs a.active, nav.tabs a:hover { color:var(--accent);
               border-bottom-color:var(--accent); }
  .diffwrap { overflow-x:auto; }
  table.diff { font-size:.78rem; border-collapse:collapse; width:100%; }
  table.diff th, table.diff td { padding:2px 6px; vertical-align:top;
                                 border:1px solid #e5e7eb; }
  table.diff .diff_header { background:#f3f4f6; color:var(--muted); }
  label { font-size:.85rem; color:var(--muted); }
</style>
</head>
<body>
<header>
  <h1>🔭 Veille concurrentielle</h1>
  <a href="/">Alertes</a>
  <a href="/snapshots">Instantanés</a>
  <a href="/rapports">Rapports</a>
  <form class="inline" method="post" action="/scan">
    <button id="scanbtn" onclick="this.textContent='Scan en cours…';this.disabled=true;this.form.submit();">Lancer un scan</button>
  </form>
</header>
<main>
<div class="flash" id="flash">{flash}</div>
{body}
</main>
</body>
</html>"""


def esc(s):
    return html.escape(str(s), quote=True)


def render_page(body, flash=""):
    page = PAGE
    page = page.replace("{body}", body)
    page = page.replace("{flash}", esc(flash) if flash else "")
    return page


def fmt_ts(ts):
    from datetime import datetime
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M")


def alerts_page(store, settings, query, flash=""):
    q_comp = query.get("competitor", [""])[0]
    q_kind = query.get("kind", [""])[0]

    rows = store.all_alerts()
    kinds = sorted({r[2] for r in rows})
    comps = sorted({r[0] for r in rows})

    filtered = [r for r in rows
                if (not q_comp or r[0] == q_comp)
                and (not q_kind or r[2] == q_kind)]

    err_count = sum(1 for r in rows if r[2] == "error")
    kw_count = sum(1 for r in rows if r[2] == "keyword")
    chg_count = sum(1 for r in rows if r[2] in ("page_changed", "pricing_changed", "new_item"))

    stats = f"""
<div class="stats">
  <div class="stat"><b>{len(rows)}</b><span>alertes au total</span></div>
  <div class="stat"><b>{chg_count}</b><span>changements détectés</span></div>
  <div class="stat"><b>{kw_count}</b><span>mots-clés repérés</span></div>
  <div class="stat"><b>{err_count}</b><span>erreurs de collecte</span></div>
</div>"""

    options_comp = "".join(
        f'<option{" selected" if c == q_comp else ""}>{esc(c)}</option>'
        for c in comps)
    options_kind = "".join(
        f'<option{" selected" if k == q_kind else ""}>{esc(k)}</option>'
        for k in kinds)

    filters = f"""
<div class="card">
<form class="inline" method="get" action="/">
  <select name="competitor"><option value="">Tous concurrents</option>{options_comp}</select>
  <select name="kind"><option value="">Tous types</option>{options_kind}</select>
  <button>Filtrer</button>
</form>
</div>"""

    if not filtered:
        rows_html = '<p class="muted">Aucune alerte ne correspond aux filtres.</p>'
    else:
        trs = []
        for competitor, url, kind, detail, detected_at in filtered[:500]:
            trs.append(f"""<tr>
<td>{fmt_ts(detected_at)}</td>
<td><b>{esc(competitor)}</b></td>
<td><span class="badge b-{esc(kind)}">{esc(kind)}</span></td>
<td>{esc(detail)}<div class="url"><a href="{esc(url)}">{esc(url)}</a></div></td>
<td><a href="/snapshot?u={urllib.parse.quote(url, safe="")}&c={urllib.parse.quote(competitor, safe="")}">voir</a></td>
</tr>""")
        rows_html = ("<table><tr><th>Date</th><th>Concurrent</th><th>Type</th>"
                     "<th>Détail</th><th></th></tr>" + "".join(trs) + "</table>")

    body = stats + filters + f'<div class="card"><h2>Alertes</h2>{rows_html}</div>'
    return render_page(body, flash)


def snapshots_page(store, settings, flash=""):
    rows = store.query(
        "SELECT competitor, url, title, fetched_at, content_hash FROM snapshots "
        "ORDER BY fetched_at DESC")
    if not rows:
        body = '<p class="muted">Aucun instantané. Lancez un scan.</p>'
        return render_page(body)
    trs = []
    seen = set()
    for competitor, url, title, fetched_at, chash in rows:
        if (competitor, url) in seen:
            continue
        seen.add((competitor, url))
        trs.append(f"""<tr>
<td><b>{esc(competitor)}</b></td>
<td>{esc(title)}</td>
<td class="url">{esc(url)}</td>
<td>{fmt_ts(fetched_at)}</td>
<td><a href="/snapshot?u={urllib.parse.quote(url, safe="")}&c={urllib.parse.quote(competitor, safe="")}">consulter</a></td>
</tr>""")
    body = ('<div class="card"><h2>Sources surveillées (dernier instantané)</h2><table>'
            "<tr><th>Concurrent</th><th>Titre</th><th>URL</th><th>Dernier scan</th><th></th></tr>"
            + "".join(trs) + "</table></div>")
    return render_page(body)


def _version_select(name, rows, selected):
    return "".join(
        f'<option value="{i}"{" selected" if i == selected else ""}>'
        f'{fmt_ts(r[2])}</option>'
        for i, r in enumerate(rows))


def snapshot_page(store, settings, query, flash=""):
    url = query.get("u", [""])[0]
    competitor = query.get("c", [""])[0]
    if not url or not competitor:
        body = '<p class="muted">Paramètres manquants.</p>'
        return render_page(body)
    rows = store.query(
        "SELECT title, content, fetched_at FROM snapshots "
        "WHERE competitor=? AND url=? ORDER BY fetched_at DESC",
        (competitor, url))
    if not rows:
        body = '<p class="muted">Aucun instantané pour cette source.</p>'
        return render_page(body)

    try:
        v = int(query.get("v", ["0"])[0])
    except ValueError:
        v = 0
    v = max(0, min(v, len(rows) - 1))

    selects = _version_select("v", rows, v)
    # Sélecteurs de comparaison : a = version de référence, b = version comparée
    diff_selects = "".join(
        f'<select name="{name}">{_version_select(name, rows, sel)}</select>'
        for name, sel in (("a", min(1, len(rows) - 1)), ("b", 0)))
    diff_form = ""
    if len(rows) >= 2:
        diff_form = f"""
<form class="inline" method="get" action="/diff">
  <input type="hidden" name="u" value="{esc(url)}">
  <input type="hidden" name="c" value="{esc(competitor)}">
  <label>Comparer</label>
  {diff_selects}
  <button>Comparaison côte à côte</button>
</form>"""
    body = f"""
<div class="card">
<h2>{esc(rows[v][0] or url)}</h2>
<p class="muted">{esc(competitor)} — <span class="url">{esc(url)}</span></p>
<form class="inline" method="get" action="/snapshot">
  <input type="hidden" name="u" value="{esc(url)}">
  <input type="hidden" name="c" value="{esc(competitor)}">
  <select name="v">{selects}</select>
  <button>Afficher</button>
</form>
{diff_form}
<p><b>Historique :</b> {len(rows)} instantané(s)</p>
<pre>{esc(rows[v][1])}</pre>
</div>"""
    return render_page(body)


def diff_page(store, settings, query, flash=""):
    """Comparaison côte à côte de deux versions d'une même source."""
    import difflib

    url = query.get("u", [""])[0]
    competitor = query.get("c", [""])[0]
    if not url or not competitor:
        body = '<p class="muted">Paramètres manquants.</p>'
        return render_page(body)
    rows = store.query(
        "SELECT title, content, fetched_at FROM snapshots "
        "WHERE competitor=? AND url=? ORDER BY fetched_at DESC",
        (competitor, url))
    if len(rows) < 2:
        body = ('<p class="muted">Il faut au moins deux instantanés pour comparer '
                'cette source. Lancez des scans réguliers.</p>')
        return render_page(body)

    def _idx(name, default):
        try:
            return int(query.get(name, [str(default)])[0])
        except ValueError:
            return default

    a = max(0, min(_idx("a", 1), len(rows) - 1))
    b = max(0, min(_idx("b", 0), len(rows) - 1))

    # a = version plus ancienne (gauche), b = plus récente (droite)
    if rows[a][2] < rows[b][2]:
        old, new = rows[a], rows[b]
    else:
        old, new = rows[b], rows[a]

    old_lines = old[1].split(". ")
    new_lines = new[1].split(". ")
    hd = difflib.HtmlDiff(tabsize=2, wrapcolumn=60)
    table = hd.make_table(
        old_lines, new_lines,
        fromdesc=f"Avant — {fmt_ts(old[2])}",
        todesc=f"Après — {fmt_ts(new[2])}",
        context=False, numlines=5)

    selects = "".join(
        f'<select name="{name}">{_version_select(name, rows, sel)}</select>'
        for name, sel in (("a", rows.index(old)), ("b", rows.index(new))))
    body = f"""
<div class="card">
<h2>Comparaison — {esc(old[0] or url)}</h2>
<p class="muted">{esc(competitor)} — <span class="url">{esc(url)}</span></p>
<form class="inline" method="get" action="/diff">
  <input type="hidden" name="u" value="{esc(url)}">
  <input type="hidden" name="c" value="{esc(competitor)}">
  {selects}
  <button>Comparer</button>
</form>
<div class="diffwrap">{table}</div>
<p><a href="/snapshot?u={urllib.parse.quote(url, safe="")}&c={urllib.parse.quote(competitor, safe="")}">← Retour à l'instantané</a></p>
</div>"""
    return render_page(body)


def reports_page(store, settings, flash=""):
    reports_dir = settings.report_dir
    entries = []
    if os.path.isdir(reports_dir):
        for name in sorted(os.listdir(reports_dir), reverse=True):
            if name.endswith(".md"):
                entries.append(name)
    if not entries:
        body = '<p class="muted">Aucun rapport généré. Lancez un scan.</p>'
        return render_page(body)

    selected = entries[0]
    trs = "".join(
        f'<tr><td class="url">{esc(n)}</td>'
        f'<td><a href="/rapport?n={urllib.parse.quote(n, safe="")}">consulter</a></td></tr>'
        for n in entries)
    list_card = ('<div class="card"><h2>Rapports</h2><table><tr><th>Fichier</th><th></th></tr>'
                 + trs + "</table></div>")
    body = list_card
    return render_page(body)


def report_page(store, settings, query, flash=""):
    name = os.path.basename(query.get("n", [""])[0])
    if not name.endswith(".md"):
        body = '<p class="muted">Rapport introuvable.</p>'
        return render_page(body)
    path = os.path.join(settings.report_dir, name)
    if not os.path.isfile(path):
        body = '<p class="muted">Rapport introuvable.</p>'
        return render_page(body)
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    body = f'<div class="card"><h2>{esc(name)}</h2><pre>{esc(content)}</pre></div>'
    return render_page(body)


class ScanLock:
    def __init__(self):
        self.lock = threading.Lock()

    def try_acquire(self):
        return self.lock.acquire(blocking=False)

    def release(self):
        self.lock.release()


SCAN_LOCK = ScanLock()


def make_handler(settings, store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            print(f"[web] {self.address_string()} {fmt % args}")

        def _send_html(self, code, content):
            data = content.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _redirect(self, to, flash=""):
            self.send_response(303)
            loc = to
            if flash:
                sep = "&" if "?" in to else "?"
                loc = f"{to}{sep}flash={urllib.parse.quote(flash)}"
            self.send_header("Location", loc)
            self.end_headers()

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            flash = query.get("flash", [""])[0]

            if parsed.path in ("/", "/alertes"):
                self._send_html(200, alerts_page(store, settings, query, flash))
            elif parsed.path == "/snapshots":
                self._send_html(200, snapshots_page(store, settings, flash))
            elif parsed.path == "/snapshot":
                self._send_html(200, snapshot_page(store, settings, query, flash))
            elif parsed.path == "/diff":
                self._send_html(200, diff_page(store, settings, query, flash))
            elif parsed.path == "/rapports":
                self._send_html(200, reports_page(store, settings, flash))
            elif parsed.path == "/rapport":
                self._send_html(200, report_page(store, settings, query, flash))
            elif parsed.path == "/health":
                data = json.dumps({"status": "ok"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self._redirect("/", "Page inconnue — retour aux alertes")

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/scan":
                if not SCAN_LOCK.try_acquire():
                    self._redirect("/", "Un scan est déjà en cours…")
                    return
                try:
                    from .agent import _keywords_for
                    keywords = _keywords_for(settings)
                    run_collection(settings, store, keywords)
                    write_report(settings, store, days=1)
                    self._redirect("/", "Scan terminé — rapport généré")
                except Exception as exc:
                    self._redirect("/", f"Erreur pendant le scan : {exc}")
                finally:
                    SCAN_LOCK.release()
            else:
                self._redirect("/")

    return Handler


def serve(settings, host="127.0.0.1", port=8080):
    store = Store(settings.db_path)
    handler = make_handler(settings, store)
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"Interface web : http://{host}:{port} (Ctrl+C pour arrêter)")
    httpd.serve_forever()

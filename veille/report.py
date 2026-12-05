"""Génération de rapports Markdown."""

import os
import time
from datetime import datetime


def render_report(settings, store, days=1):
    since = time.time() - days * 86400
    alerts = store.recent_alerts(since)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [f"# Rapport de veille concurrentielle — {now}", ""]
    if not alerts:
        lines.append("Aucun changement détecté sur la période.")
    else:
        lines.append(f"**{len(alerts)} alerte(s) sur les {days} derniers jour(s)**")
        lines.append("")
        for competitor, url, kind, detail, detected_at in alerts:
            dt = datetime.fromtimestamp(detected_at).strftime("%Y-%m-%d %H:%M")
            lines.append(f"- `{dt}` **{competitor}** — {kind} : {detail} ({url})")
    return "\n".join(lines) + "\n"


def write_report(settings, store, days=1):
    os.makedirs(settings.report_dir, exist_ok=True)
    name = datetime.now().strftime("rapport_%Y%m%d_%H%M.md")
    path = os.path.join(settings.report_dir, name)
    content = render_report(settings, store, days)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path

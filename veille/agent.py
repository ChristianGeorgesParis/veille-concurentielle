"""Point d'entrée CLI de l'agent de veille concurrentielle."""

import argparse
import os
import sys

from .config import load_config, load_keywords
from .report import write_report
from .storage import Store
from .collectors import run_collection


def _keywords_for(settings, keywords_path=None):
    if settings.keywords:
        return settings.keywords
    path = keywords_path or "keywords.txt"
    if not os.path.exists(path):
        path = os.path.join(
            os.path.dirname(os.path.abspath(settings.db_path)), "keywords.txt")
    return load_keywords(path)


def cmd_scan(args, settings):
    store = Store(settings.db_path)
    keywords = _keywords_for(settings, args.keywords)
    results = run_collection(settings, store, keywords)
    for line in results:
        print(line)
    report = write_report(settings, store, days=args.days)
    print(f"\nRapport écrit : {report}")
    return 0


def cmd_alerts(args, settings):
    store = Store(settings.db_path)
    alerts = store.all_alerts()
    if not alerts:
        print("Aucune alerte enregistrée.")
        return 0
    from datetime import datetime
    for competitor, url, kind, detail, detected_at in alerts:
        dt = datetime.fromtimestamp(detected_at).strftime("%Y-%m-%d %H:%M")
        print(f"{dt}  {competitor:20s} {kind:15s} {detail}  <{url}>")
    return 0


def cmd_report(args, settings):
    store = Store(settings.db_path)
    path = write_report(settings, store, days=args.days)
    print(f"Rapport écrit : {path}")
    return 0


def cmd_serve(args, settings):
    from .web import serve
    serve(settings, host=args.host, port=args.port)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="veille",
        description="Agent de veille concurrentielle autohébergé",
    )
    parser.add_argument("-c", "--config", default="config.yaml",
                        help="Chemin du fichier config.yaml")
    parser.add_argument("--keywords", default="keywords.txt",
                        help="Fichier de mots-clés (un par ligne)")
    sub = parser.add_subparsers(dest="command")

    p_scan = sub.add_parser("scan", help="Collecter les sources et détecter les changements")
    p_scan.add_argument("--days", type=int, default=1,
                         help="Fenêtre du rapport en jours")
    p_scan.set_defaults(func=cmd_scan)

    p_alerts = sub.add_parser("alerts", help="Lister toutes les alertes")
    p_alerts.set_defaults(func=cmd_alerts)

    p_report = sub.add_parser("report", help="Générer un rapport Markdown")
    p_report.add_argument("--days", type=int, default=1)
    p_report.set_defaults(func=cmd_report)

    p_serve = sub.add_parser("serve", help="Interface web locale de consultation")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)
    p_serve.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1

    settings = load_config(args.config)
    return args.func(args, settings)


if __name__ == "__main__":
    sys.exit(main())

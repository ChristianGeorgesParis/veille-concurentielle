"""Chargement et validation de la configuration YAML."""

import os
from dataclasses import dataclass, field

import yaml


@dataclass
class Competitor:
    name: str
    sources: list


@dataclass
class Settings:
    competitors: list
    db_path: str
    report_dir: str
    keywords: list = field(default_factory=list)
    user_agent: str = "veille-agent/1.1 (+self-hosted)"
    timeout: int = 20


def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if not isinstance(raw, dict):
        raise ValueError("Configuration invalide : la racine doit être un mapping")

    competitors = []
    for c in raw.get("competitors", []):
        if "name" not in c or "sources" not in c:
            raise ValueError("Chaque concurrent exige 'name' et 'sources'")
        competitors.append(Competitor(name=c["name"], sources=list(c["sources"])))

    if not competitors:
        raise ValueError("Aucun concurrent configuré")

    base = os.path.dirname(os.path.abspath(path))
    settings = Settings(
        competitors=competitors,
        db_path=raw.get("db_path", os.path.join(base, "veille.db")),
        report_dir=raw.get("report_dir", os.path.join(base, "reports")),
        keywords=list(raw.get("keywords", [])),
        user_agent=raw.get("user_agent", "veille-agent/1.1 (+self-hosted)"),
        timeout=int(raw.get("timeout", 20)),
    )
    return settings


def load_keywords(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

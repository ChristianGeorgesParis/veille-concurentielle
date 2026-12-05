# Agent de veille concurrentielle — autohébergé (Linux)

Agent Python autohébergé qui surveille vos concurrents : pages web, blogs/actualités (RSS) et pages de tarifs. Il détecte les changements de contenu, repère des mots-clés sensibles (lancement, promotion, levée de fonds…), génère des rapports Markdown et expose une **interface web locale** de consultation. Données 100 % locales (SQLite), aucune dépendance à un service tiers.

## Fonctionnalités

- **Surveillance multi-sources** par concurrent : pages web, flux RSS, pages de tarifs
- **Détection de changements** par hachage SHA-256 — alertes `page_changed`, `pricing_changed`, `new_item`
- **Mots-clés** : alerte dès qu'un terme sensible apparaît
- **Rapports Markdown** horodatés
- **Interface web locale** (`serve`) : tableau de bord des alertes avec filtres,
  consultation des instantanés et de leur historique, lecture des rapports,
  et déclenchement manuel d'un scan — bibliothèque standard uniquement
- **CLI** : `scan`, `alerts`, `report`, `serve`
- **Planification** : units systemd fournis (scan toutes les 6 h + service web)
- **Stockage local** SQLite, aucun envoi de données externe

## Installation

```bash
sudo useradd --system --home /var/lib/veille veille
sudo mkdir -p /opt/veille /etc/veille /var/lib/veille
sudo cp -r veille /opt/veille/
sudo cp config.example.yaml /etc/veille/config.yaml
sudo cp keywords.example.txt /etc/veille/keywords.txt

python3 -m venv /opt/veille/venv
sudo /opt/veille/venv/bin/pip install requests beautifulsoup4 feedparser pyyaml
```

## Configuration

Éditez `/etc/veille/config.yaml` — liste des concurrents, leurs sources
(types : `web`, `rss`, `pricing`), les mots-clés, et les chemins
`db_path` / `report_dir`. Voir `config.example.yaml`.

## Utilisation

```bash
CFG=/etc/veille/config.yaml
PY=/opt/veille/venv/bin/python

# Scan manuel + rapport
cd /opt/veille && sudo -u veille $PY -m veille.agent -c $CFG scan

# Lister les alertes
sudo -u veille $PY -m veille.agent -c $CFG alerts

# Interface web locale : http://127.0.0.1:8080
cd /opt/veille && sudo -u veille $PY -m veille.agent -c $CFG serve --host 127.0.0.1 --port 8080
```

### Interface web

Lancée via `serve` (par défaut sur `127.0.0.1:8080`, accessible uniquement en local,
aucune dépendance tierce). Pages disponibles :

| Page | Contenu |
|---|---|
| `/` | Tableau de bord : statistiques, alertes filtrables (concurrent / type), badges par type |
| `/snapshots` | Sources surveillées et date du dernier scan |
| `/snapshot?u=…&c=…` | Contenu d'un instantané + navigation dans l'historique |
| `/diff?u=…&c=…&a=…&b=…` | **Comparaison côte à côte** de deux versions : changements et ajouts surlignés (difflib) |
| `/rapports` et `/rapport?n=…` | Rapports Markdown générés, lecture intégrée |
| `/health` | Sonde JSON pour supervision |
| Bouton « Lancer un scan » | Déclenche une collecte immédiate (verrou anti double-scan) |

Pour consulter depuis un autre poste du réseau local, remplacez `--host 127.0.0.1`
par `--host 0.0.0.0` **uniquement sur un réseau de confiance** (pas d'authentification intégrée ;
passez par un tunnel SSH ou un reverse-proxy avec authentification sinon).

## Planification (systemd)

```bash
sudo cp veille.service veille-timer.service veille-web.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now veille-timer.service   # scan toutes les 6 h
sudo systemctl enable --now veille-web.service      # interface web persistante
```

Alternative cron :

```cron
0 */6 * * * cd /opt/veille && /opt/veille/venv/bin/python -m veille.agent -c /etc/veille/config.yaml scan
```

## Notes

- Le premier scan pose la baseline (pas d'alertes) ; les suivants comparent avec l'instantané précédent.
- Respectez les CGV/CGU des sites surveillés ; limitez la fréquence des scans si demandé par l'éditeur.

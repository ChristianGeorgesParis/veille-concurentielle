"""Collecteurs : pages web, flux RSS, pages de tarifs."""

import re

import requests
from bs4 import BeautifulSoup


def fetch(url, settings):
    resp = requests.get(
        url,
        headers={"User-Agent": settings.user_agent},
        timeout=settings.timeout,
    )
    resp.raise_for_status()
    return resp


def extract_main_text(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    return text


def normalize_whitespace(text):
    return re.sub(r"\s+", " ", text).strip()


def collect_web_page(competitor, url, store, settings, keywords):
    resp = fetch(url, settings)
    soup = BeautifulSoup(resp.text, "html.parser")
    title = (soup.title.get_text(strip=True) if soup.title else "") or url
    content = extract_main_text(resp.text)

    prev = store.latest_hash(competitor.name, url)
    new_hash = store.save_snapshot(competitor.name, url, title, content)

    if prev is not None and prev != new_hash:
        store.save_alert(competitor.name, url, "page_changed",
                         f"Changement détecté sur « {title} »")

    for kw in keywords:
        if kw.lower() in content.lower():
            store.save_alert(competitor.name, url, "keyword",
                             f"Mot-clé « {kw} » détecté")
            break
    return f"page: {url}"


def collect_rss(competitor, url, store, settings, keywords):
    import feedparser

    feed = feedparser.parse(url)
    count = 0
    for entry in feed.entries:
        title = getattr(entry, "title", "") or ""
        summary = getattr(entry, "summary", "") or ""
        link = getattr(entry, "link", "") or url
        content = normalize_whitespace(f"{title} {summary}")

        prev = store.latest_hash(competitor.name, link)
        new_hash = store.save_snapshot(competitor.name, link, title, content)
        if prev is not None and prev != new_hash:
            store.save_alert(competitor.name, link, "new_item",
                             f"Nouvel article : {title}")
        for kw in keywords:
            if kw and kw.lower() in content.lower():
                store.save_alert(competitor.name, link, "keyword",
                                 f"Mot-clé « {kw} » dans : {title}")
                break
        count += 1
    return f"rss: {url} ({count} entrées)"


def collect_pricing(competitor, url, store, settings, keywords):
    resp = fetch(url, settings)
    soup = BeautifulSoup(resp.text, "html.parser")

    prices = []
    for el in soup.find_all(string=re.compile(r"(\d[\s.,]*\s?(?:€|EUR|€\b))", re.I)):
        prices.append(normalize_whitespace(str(el)))
    content = " | ".join(prices) if prices else extract_main_text(resp.text)
    title = (soup.title.get_text(strip=True) if soup.title else "") or url

    prev = store.latest_hash(competitor.name, url)
    new_hash = store.save_snapshot(competitor.name, url, title, content)
    if prev is not None and prev != new_hash:
        store.save_alert(competitor.name, url, "pricing_changed",
                         "Changement probable de tarifs détecté")
    return f"pricing: {url} ({len(prices)} prix repérés)"


COLLECTORS = {
    "web": collect_web_page,
    "rss": collect_rss,
    "pricing": collect_pricing,
}


def parse_source(source):
    if isinstance(source, str):
        return "web", source
    if isinstance(source, dict) and "url" in source:
        return source.get("type", "web"), source["url"]
    raise ValueError(f"Source invalide : {source!r}")


def run_collection(settings, store, keywords):
    results = []
    for competitor in settings.competitors:
        for source in competitor.sources:
            kind, url = parse_source(source)
            collector = COLLECTORS.get(kind)
            if collector is None:
                results.append(f"IGNORÉ (type inconnu {kind!r}): {url}")
                continue
            try:
                results.append(
                    f"[{competitor.name}] {collector(competitor, url, store, settings, keywords)}")
            except Exception as exc:
                results.append(f"[{competitor.name}] ERREUR {url}: {exc}")
                store.save_alert(competitor.name, url, "error", str(exc))
    return results

#!/usr/bin/env python3
"""
lfbb_scraper.py - Extraction d'un profil joueur LFBB (Tournament Software). Version rapide.

    pip install requests beautifulsoup4 playwright   (+ playwright install chromium)   [lxml facultatif, accélère l'analyse]

    python lfbb_scraper.py --browser --url "https://lfbb.tournamentsoftware.com/player-profile/<GUID>" --out player.json
    python lfbb_scraper.py --browser --url "<...>" --tabs tournaments,leagues --rating --out player.json
    python lfbb_scraper.py --html profil.html --out player.json          (page enregistrée depuis le navigateur)

Accélérations :
  - un seul navigateur pour toute la commande (profil + onglets + classement), cookies acceptés une fois ;
  - images, polices, publicités et statistiques bloquées ; attentes sur les éléments (pas de pauses fixes) ;
  - onglets supplémentaires lus par requête HTTP directe (sans affichage) avec les cookies du navigateur ;
  - analyse HTML avec lxml si disponible ; cache disque 6 h (.cache_lfbb/).
Option --rating : ajoute le contenu de l'onglet Classement (matchs pris en compte + points) via lfbb_rating.py.
Si la page n'est pas un vrai profil, aucun JSON n'est créé et la page reçue est enregistrée dans debug_last_page.html.
"""
import argparse, hashlib, json, re, time
from datetime import datetime
from pathlib import Path
import requests
from bs4 import BeautifulSoup

try:
    import lxml  # noqa: F401
    PARSER = "lxml"
except ImportError:
    PARSER = "html.parser"

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
           "Accept-Language": "fr-BE,fr;q=0.9"}
DELAY, CACHE, TTL = 1.0, Path(".cache_lfbb"), 6 * 3600
PALIERS = {1: 1373, 2: 951, 3: 659, 4: 457, 5: 316, 6: 219, 7: 152, 8: 105, 9: 73, 10: 51, 11: 35, 12: None}


class PageBloquee(Exception):
    pass


def est_valide(html):
    return bool(html) and "media__title--large" in html


# ------------------------------------------------------------------ récupération
def _cache_file(url):
    CACHE.mkdir(exist_ok=True)
    return CACHE / ("page_" + hashlib.sha1(url.encode()).hexdigest() + ".html")


def cache_lire(url):
    f = _cache_file(url)
    if f.exists() and time.time() - f.stat().st_mtime < TTL:
        return f.read_text(encoding="utf-8")
    return None


def cache_ecrire(url, html):
    if est_valide(html):
        _cache_file(url).write_text(html, encoding="utf-8")


def fetch(url, use_cache=True, cookie=None):
    """Requête HTTP simple (sans navigateur). Peut être bloquée par le cookiewall : préférez --browser."""
    if use_cache and (h := cache_lire(url)):
        return h
    headers = dict(HEADERS)
    if cookie:
        headers["Cookie"] = cookie
    r = requests.get(url, headers=headers, timeout=20, allow_redirects=True)
    print(f"[fetch] HTTP {r.status_code} - URL finale : {r.url} - {len(r.text)} caractères")
    Path("debug_last_page.html").write_text(r.text, encoding="utf-8")
    if "cookiewall" in r.url.lower():
        raise PageBloquee("Redirection vers le cookiewall. Utilisez --browser ou --cookie.")
    if r.status_code >= 400:
        raise PageBloquee(f"HTTP {r.status_code} (accès automatisé refusé ?). Utilisez --browser.")
    cache_ecrire(url, r.text)
    return r.text


class Session:
    """Un navigateur Chromium réutilisé pour toute la commande (ou le serveur)."""
    def __init__(self, headless=True):
        from playwright.sync_api import sync_playwright
        import lfbb_rating as R
        self.R = R
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=headless)
        self.ctx = R.nouveau_contexte(self.browser)

    def page_profil(self, url, marqueur="h2.media__title--large"):
        """Affiche la page dans le navigateur (gère le cookiewall)."""
        page = self.ctx.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            self.R.accepter_cookies(page, marqueur)
            html = page.content()
        finally:
            page.close()
        Path("debug_last_page.html").write_text(html, encoding="utf-8")
        return html

    def requete(self, url):
        """Lecture HTTP directe avec les cookies du navigateur (bien plus rapide qu'un affichage)."""
        r = self.ctx.request.get(url, headers={"Accept-Language": "fr-BE,fr;q=0.9"}, timeout=30000)
        return r.text() if r.ok else ""

    def onglet(self, url):
        if h := cache_lire(url):
            return h
        html = self.requete(url)
        if not est_valide(html):                      # repli : affichage complet
            html = self.page_profil(url)
        cache_ecrire(url, html)
        return html

    def rating(self, url):
        page = self.ctx.new_page()
        try:
            return self.R.lire_rating(page, url)
        finally:
            page.close()

    def close(self):
        self.browser.close()
        self._pw.stop()


# ------------------------------------------------------------------ analyse
def soupe(html):
    return BeautifulSoup(html, PARSER)


def txt(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)) if el else ""


def num(s):
    m = re.search(r"-?\d+(?:[.,]\d+)?", s or "")
    return float(m.group(0).replace(",", ".")) if m else None


def parse_header(soup):
    h2 = soup.select_one("h2.media__title--large")
    nom_complet = txt(h2.select_one(".nav-link__value")) if h2 else ""
    aside = txt(h2.select_one(".media__title-aside")) if h2 else ""
    affil = re.sub(r"\D", "", aside) or None
    parts = nom_complet.split()
    prenom, nom = (parts[0], " ".join(parts[1:])) if parts else ("", "")
    club = txt(soup.select_one("#mediaContentSubinfo .media__subheading a")) or None
    fav = soup.select_one("[data-uldata2]")
    guid = fav.get("data-uldata2") if fav else None
    classements = {}
    for tag in soup.select("#mediaContentSubinfo span.tag-duo"):
        label = (tag.get("data-original-title") or tag.get("title") or "").strip().lower()
        key = {"simple": "S", "double": "D", "mixte": "M"}.get(label)
        if key:
            classements[key] = {"classement": int(num(txt(tag.select_one(".tag-duo__title")))),
                                "valeur": num(txt(tag.select_one(".tag-duo__value")))}
    return {"guid": guid, "nom_complet": nom_complet, "prenom": prenom, "nom": nom,
            "affiliation": affil, "club": club, "classements": classements}


def parse_stats(soup):
    out = {}
    for pane_id, key in (("tabStatsTotal", "total"), ("tabStatsSingles", "S"),
                         ("tabStatsDoubles", "D"), ("tabStatsMixed", "M")):
        pane = soup.find(id=pane_id)
        if not pane:
            continue
        d = {}
        for item in pane.select(".list__item"):
            label = txt(item.select_one(".list__label"))
            m = re.search(r"(\d+)\s*/\s*(\d+)\s*\((\d+)\)", txt(item.select_one(".list__value")))
            if label and m:
                d["carriere" if "Carri" in label else "cette_annee" if "ann" in label.lower() else label] = {
                    "victoires": int(m.group(1)), "defaites": int(m.group(2)), "total": int(m.group(3))}
        out[key] = d
    return out


def discipline(event, n_players):
    e = (event or "").upper()
    if n_players == 1:
        return "S"
    return "M" if re.search(r"\b(MX|DX|XD|MIXTE|MIXED)\b", e) else "D"


def parse_matches(soup, affil=None, player_name=""):
    matches = []
    for li in soup.select("li.list__item"):
        media = li.select_one("h4.media__title a.media__link")
        if not media or not li.select("ol.match-group"):
            continue
        tournoi = txt(media)
        tid = re.search(r"id=([0-9A-Fa-f-]{36})", media.get("href", ""))
        times = li.select("time[datetime]")
        debut = times[0]["datetime"][:10] if times else None
        event = tableau = ""
        for node in li.find_all(["h4", "h5", "ol"]):
            cls = node.get("class") or []
            if node.name == "h4" and "module-divider" in cls:
                event = txt(node).replace("Événement:", "").strip()
            elif node.name == "h5" and "module-divider" in cls:
                tableau = txt(node)
            elif node.name == "ol" and "match-group" in cls:
                for m in node.select("div.match"):
                    rows = m.select("div.match__row")
                    if len(rows) != 2:
                        continue
                    side = lambda r: [txt(x) for x in r.select(".match__row-title-value")]
                    h2h = m.select_one("a.match__btn-h2h")
                    ids = re.findall(r"T([12])P([12])MemberID=(\d+)", h2h["href"]) if h2h else []
                    t1 = [i for t, p, i in ids if t == "1"]
                    t2 = [i for t, p, i in ids if t == "2"]
                    r1, r2 = side(rows[0]), side(rows[1])
                    if affil and affil in t2:
                        flip = True
                    elif affil and affil in t1:
                        flip = False
                    else:
                        flip = bool(player_name) and player_name in r2
                    mine, opp = (r2, r1) if flip else (r1, r2)
                    mine_ids, opp_ids = (t2, t1) if flip else (t1, t2)
                    sets = []
                    for ul in m.select("ul.points"):
                        c = [num(txt(x)) for x in ul.select("li.points__cell")]
                        if len(c) == 2 and None not in c:
                            sets.append([int(c[1]), int(c[0])] if flip else [int(c[0]), int(c[1])])
                    status = txt(m.select_one(".match__status"))
                    won0 = "has-won" in (rows[0].get("class") or [])
                    won1 = "has-won" in (rows[1].get("class") or [])
                    res = ("W" if (won1 if flip else won0) else "L") if (won0 or won1) else None
                    foot = [txt(x) for x in m.select(".match__footer-list-item")]
                    dm = re.search(r"(\d{2})-(\d{2})-(\d{2})", foot[0]) if foot else None
                    date = f"20{dm.group(3)}-{dm.group(2)}-{dm.group(1)}" if dm else debut
                    disc = {"S": "S", "D": "D", "M": "M", "X": "M"}.get(status.upper()) or discipline(event, len(mine))
                    matches.append({"tournoi_id": tid.group(1) if tid else None, "tournoi": tournoi,
                                    "evenement": event, "tableau": tableau,
                                    "tour": txt(m.select_one(".match__header-title-item")),
                                    "date": date, "discipline": disc,
                                    "joueur_et_partenaire": mine, "adversaires": opp,
                                    "affiliations_equipe": mine_ids, "affiliations_adverses": opp_ids,
                                    "sets": sets, "resultat": res, "statut": status,
                                    "points": None, "source": "tournoi"})
    matches.sort(key=lambda x: x["date"] or "", reverse=True)
    return matches


def parse_leagues(soup):
    return [{"equipe": m.group(1).strip(), "numero": m.group(2)}
            for m in re.finditer(r"([A-Za-zÀ-ÿ0-9 '\-]+ \d+ \((?:M|D|Mx)\)) \[(\d+)\]", soup.get_text(" "))]


def moyenne(points):
    zeros = sum(1 for p in points if p == 0)
    wins = sorted((p for p in points if p > 0), reverse=True)
    best = None
    for k in range(len(wins), -1, -1):
        total = sum(wins[:k]); n = k + zeros; div = max(n, 7)
        s = {"victoires": k, "matchs": n, "total": total, "diviseur": div, "moyenne": total / div}
        if best is None or s["moyenne"] > best["moyenne"]:
            best = s
    return best


def classement_pour(avg):
    return next((r for r in range(1, 12) if avg >= PALIERS[r]), 12)


def build(html, source=""):
    soup = soupe(html)
    data = {"source": source, "extrait_le": datetime.now().isoformat(timespec="seconds"),
            **parse_header(soup), "statistiques": parse_stats(soup), "interclubs": parse_leagues(soup)}
    data["matchs"] = parse_matches(soup, data["affiliation"], data["nom_complet"])
    return data


def merge(a, b):
    key = lambda m: (m["tournoi_id"], m["tableau"], m["tour"], m["date"], tuple(m["adversaires"]))
    seen = {key(m) for m in a["matchs"]}
    a["matchs"] += [m for m in b["matchs"] if key(m) not in seen]
    a["matchs"].sort(key=lambda x: x["date"] or "", reverse=True)
    return a


# ------------------------------------------------------------------ programme
def main():
    ap = argparse.ArgumentParser(description="Extraction d'un profil joueur LFBB")
    ap.add_argument("--url"); ap.add_argument("--html"); ap.add_argument("--out", default="player.json")
    ap.add_argument("--tabs", default="", help="onglets supplémentaires, ex. tournaments,leagues")
    ap.add_argument("--rating", action="store_true", help="ajoute l'onglet Classement (matchs valides + points)")
    ap.add_argument("--cookie", help="en-tête Cookie copié depuis votre navigateur (sans --browser)")
    ap.add_argument("--browser", action="store_true", help="utilise Chromium via Playwright (recommandé)")
    ap.add_argument("--show", action="store_true", help="avec --browser : affiche la fenêtre")
    a = ap.parse_args()
    if not (a.url or a.html):
        ap.error("Indiquez --url ou --html")
    t0 = time.time()
    sess = None
    try:
        if a.html:
            html = Path(a.html).read_text(encoding="utf-8", errors="ignore")
        elif a.browser:
            sess = Session(headless=not a.show)
            html = cache_lire(a.url) or sess.page_profil(a.url)
            cache_ecrire(a.url, html)
        else:
            html = fetch(a.url, cookie=a.cookie)
        if not est_valide(html):
            raise PageBloquee("La page reçue n'est pas un profil joueur.")
        data = build(html, a.url or a.html)
        if not data["nom_complet"]:
            raise PageBloquee("Aucun nom de joueur trouvé.")
        if a.url:
            base = a.url.rstrip("/")
            for tab in filter(None, a.tabs.split(",")):
                u = base + "/" + tab
                data = merge(data, build(sess.onglet(u) if sess else fetch(u, cookie=a.cookie), tab))
            if a.rating:
                if not sess:
                    raise PageBloquee("--rating nécessite --browser.")
                data["rating"] = __import__("lfbb_rating").parse_rating(sess.rating(base + "/Rating"))
    except PageBloquee as e:
        raise SystemExit(f"ERREUR : {e}\nJSON non créé. La page reçue est dans debug_last_page.html.")
    finally:
        if sess:
            sess.close()
    Path(a.out).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK : {data['nom_complet']} ({data['affiliation']}) - {len(data['matchs'])} match(s) -> {a.out} [{time.time() - t0:.1f}s]")


if __name__ == "__main__":
    main()

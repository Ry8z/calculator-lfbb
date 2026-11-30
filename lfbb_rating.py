#!/usr/bin/env python3
"""
lfbb_rating.py - Lecture de l'onglet "Classement" (/player-profile/<GUID>/Rating) : matchs pris en compte + points.
Contient aussi les outils de navigateur partagés avec server.py et lfbb_scraper.py.

    python lfbb_rating.py --html rating.html --out rating.json
    python lfbb_rating.py --url "https://lfbb.tournamentsoftware.com/player-profile/<GUID>/Rating" --out rating.json

Règles de validité :
  - un match n'est compté que s'il affiche des points numériques (0 pour une défaite valide) ;
  - les durées (« 25m », « 1h05 », « 25 min ») ne sont JAMAIS prises pour des points ;
  - un match sans points (« - ») ou marqué « Ce résultat n'est pas pris en compte » est ignoré (pas converti en 0).
"""
import argparse, json, re, time
from pathlib import Path
from bs4 import BeautifulSoup

DISC = {"simple": "S", "double": "D", "mixte": "M"}

BLOCK_TYPES = {"image", "font", "media"}
BLOCK_DOMAINS = ("google", "doubleclick", "adsbygoogle", "googlesyndication", "googletagmanager",
                 "analytics", "facebook", "hotjar", "adform", "criteo", "amazon-adsystem")


def lancer_navigateur(pw, headless=True):
    """Chromium fourni avec Playwright ; à défaut, Chrome ou Edge déjà installés sur l'ordinateur."""
    erreurs = []
    for options in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
        try:
            return pw.chromium.launch(headless=headless, **options)
        except Exception as e:
            erreurs.append(f"{options.get('channel', 'chromium intégré')}: {str(e).splitlines()[0]}")
    raise RuntimeError("Aucun navigateur utilisable (" + " ; ".join(erreurs) + ")")


def bloquer(route):
    r = route.request
    if r.resource_type in BLOCK_TYPES or any(d in r.url for d in BLOCK_DOMAINS):
        return route.abort()
    return route.continue_()


def nouveau_contexte(browser):
    ctx = browser.new_context(locale="fr-BE")
    ctx.route("**/*", bloquer)
    return ctx


def accepter_cookies(page, marqueur, timeout_ok=6000, timeout_apres=15000):
    try:
        page.wait_for_selector(marqueur, state="attached", timeout=timeout_ok)
        return True
    except Exception:
        pass
    for label in ("Tout accepter", "Accepter", "Accept all", "J'accepte", "Continuer", "OK"):
        for role in ("button", "link"):
            el = page.get_by_role(role, name=re.compile(label, re.I))
            if el.count():
                el.first.click()
                try:
                    page.wait_for_selector(marqueur, state="attached", timeout=timeout_apres)
                    return True
                except Exception:
                    return False
    return False


JS_PARALLEL = """
async () => {
  const accs = [...document.querySelectorAll('div.accordion')];
  return await Promise.all(accs.map(async (a, i) => {
    if (a.querySelector('div.match')) return {i, etat: 'charge', info: 'deja charge'};
    const form = a.querySelector('form[action*="RatingMatchList"]');
    if (!form) return {i, etat: 'vide', info: 'pas de formulaire'};
    try {
      const r = await fetch(form.getAttribute('action'), {credentials: 'include', headers: {'X-Requested-With': 'XMLHttpRequest'}});
      const t = await r.text();
      if (!r.ok) return {i, etat: 'echec', info: 'HTTP ' + r.status};
      form.outerHTML = t;
      return {i, etat: t.includes('match') ? 'charge' : 'vide', info: 'HTTP ' + r.status + ' ' + t.length + ' car.'};
    } catch (e) { return {i, etat: 'echec', info: 'erreur ' + e}; }
  }));
}
"""


def charger_matchs(page, verbose=False):
    """Charge les matchs de chaque discipline. Une discipline sans match (réponse vide) est acceptée telle quelle ;
    le clic de secours n'est tenté que si le chargement direct a échoué."""
    res = page.evaluate(JS_PARALLEL)
    print("[rating] " + " | ".join(f"{r['i']}: {r['etat']} ({r['info']})" for r in res), flush=True)
    for r in res:
        if r["etat"] != "echec":
            continue
        i = r["i"]
        try:
            btn = page.locator("div.accordion").nth(i).locator("button.btn--more-details")
            if btn.count() and btn.first.get_attribute("aria-expanded") != "true":
                btn.first.click()
                page.wait_for_function(
                    "i => { const a = document.querySelectorAll('div.accordion')[i]; return a && a.querySelector('div.match'); }",
                    arg=i, timeout=4000)
        except Exception:
            pass


def lire_rating(page, url, verbose=False):
    page.goto(url, wait_until="domcontentloaded", timeout=45000)
    accepter_cookies(page, ".rating-header")
    charger_matchs(page, verbose)
    return page.content()


def fetch_rating_browser(url, headless=True, verbose=True):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = lancer_navigateur(pw, headless)
        page = nouveau_contexte(browser).new_page()
        html = lire_rating(page, url, verbose)
        Path("debug_last_rating.html").write_text(html, encoding="utf-8")
        browser.close()
    return html


def txt(el):
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)) if el else ""


def num(s):
    m = re.search(r"-?\d+(?:[.,]\d+)?", s or "")
    return float(m.group(0).replace(",", ".")) if m else None


def parse_date(s):
    m = re.search(r"(\d{2})-(\d{2})-(\d{2})", s or "")
    return f"20{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


INTERCLUB = re.compile(r"interclub", re.I)
NON_COMPTE = re.compile(r"pas pris en compte|not (?:be )?(?:counted|taken into account)|niet meegeteld", re.I)
DUREE = re.compile(r"\d+\s*h\s*\d{0,2}\s*(?:min|mn|m)?(?![a-z])|\d+\s*(?:min|mn|m|')(?![a-z])|\d+:\d{2}", re.I)


def valeur_points(texte):
    """Points affichés dans l'en-tête d'un match, en ignorant les durées. None si aucun point."""
    reste = DUREE.sub(" ", texte or "")
    nombres = re.findall(r"(?<![\w.,])\d+(?:[.,]\d+)?(?![\w])", reste)
    return float(nombres[-1].replace(",", ".")) if nombres else None


def points_du_match(m):
    aside = m.select_one(".match__header-aside")
    if not aside:
        return None
    for tag in aside.select(".tag--success, .tag--danger"):
        v = valeur_points(txt(tag))
        if v is not None:
            return v
    return valeur_points(txt(aside))


def parse_match(m):
    head = [txt(x) for x in m.select(".match__header-title-item")]
    points = points_du_match(m)
    note = bool(NON_COMPTE.search(str(m)))
    valide = points is not None and not note
    rows = m.select("div.match__row")
    if len(rows) != 2:
        return None
    mine_i = next((i for i, r in enumerate(rows) if r.select_one(".match__status")), None)
    status = txt(rows[mine_i].select_one(".match__status")) if mine_i is not None else ""
    if mine_i is None:
        mine_i = 0
    flip = mine_i == 1

    def side(r):
        players = []
        for v in r.select(".match__row-title-value"):
            c = num(txt(v.select_one(".match__row-title-aside")))
            players.append({"nom": txt(v.select_one(".nav-link__value")), "classement": int(c) if c is not None else None})
        return {"equipe": txt(r.select_one(".match__row-title-header")) or None, "joueurs": players}

    mine, opp = side(rows[mine_i]), side(rows[1 - mine_i])

    def total(s):
        c = [j["classement"] for j in s["joueurs"]]
        return sum(c) if c and None not in c else None

    cl_j, cl_a = total(mine), total(opp)
    # moyenne de descente : une défaite (0 point) contre un adversaire de classement supérieur est exclue
    # (simple : adversaire mieux classé ; double : total des classements de la paire adverse inférieur au nôtre)
    exclu = bool(valide and points == 0 and cl_j is not None and cl_a is not None and cl_a < cl_j)
    sets = []
    for ul in m.select("ul.points"):
        c = [num(txt(x)) for x in ul.select("li.points__cell")]
        if len(c) == 2 and None not in c:
            sets.append([int(c[1]), int(c[0])] if flip else [int(c[0]), int(c[1])])
    foot = [txt(x) for x in m.select(".match__footer-list-item")]
    competition = head[0] if len(head) > 0 else ""
    evenement = head[1] if len(head) > 1 else ""
    return {"date": parse_date(foot[0]) if foot else None,
            "competition": competition, "evenement": evenement,
            "interclub": bool(INTERCLUB.search(competition + " " + evenement)),
            "tour": head[2] if len(head) > 2 else "", "code": head[3] if len(head) > 3 else "",
            "valide": valide, "points": points if valide else None,
            "cl_joueur": cl_j, "cl_adversaire": cl_a, "exclu_descente": exclu,
            "resultat": {"V": "W", "D": "L"}.get(status.upper()),
            "joueur": mine, "adversaire": opp, "sets": sets}


def cle_interclub(x):
    """Défaites valides (0 point) d'abord, puis victoires par points décroissants, puis matchs sans points."""
    p = x["points"]
    if not x["valide"] or p is None:
        return (2, 0)
    return (0, 0) if p == 0 else (1, -p)


def ordre_lfbb(matchs):
    """Date décroissante. Un même jour : les matchs d'interclubs sont classés d'abord les défaites valides, puis les
    victoires par points décroissants (ils gardent les places qu'ils occupent) ; les matchs de tournoi restent dans
    l'ordre affiché par la LFBB."""
    par_date = {}
    for x in matchs:
        par_date.setdefault(x["date"] or "", []).append(x)
    out = []
    for d in sorted(par_date, reverse=True):
        g = list(par_date[d])
        pos = [i for i, x in enumerate(g) if x.get("interclub")]
        ic = sorted((g[i] for i in pos), key=cle_interclub)
        for p, x in zip(pos, ic):
            g[p] = x
        out += g
    return out


def moyenne_montee(points):
    zeros = sum(1 for p in points if p == 0)
    wins = sorted((p for p in points if p > 0), reverse=True)
    best = 0.0
    for k in range(len(wins), -1, -1):
        best = max(best, sum(wins[:k]) / max(k + zeros, 7))
    return best


def moyenne_descente(points):
    """Même principe que la montée, sans diviseur minimum."""
    zeros = sum(1 for p in points if p == 0)
    wins = sorted((p for p in points if p > 0), reverse=True)
    best = 0.0
    for k in range(len(wins), -1, -1):
        n = k + zeros
        if n:
            best = max(best, sum(wins[:k]) / n)
    return best


def parse_rating(html):
    soup = BeautifulSoup(html, "html.parser")
    out = {}
    for acc in soup.select("div.accordion"):
        title = acc.select_one(".rating-header__title")
        if not title:
            continue
        label = txt(title.find(string=True, recursive=False) or title).lower().split()[0]
        key = DISC.get(label)
        if not key:
            continue
        classement = num(txt(title.select_one(".tag-duo__title")))
        stats = {txt(s.select_one(".stats__title")).lower(): txt(s.select_one(".stats__value")) for s in acc.select(".stats__body")}
        nb = next((int(num(v)) for k, v in stats.items() if k.startswith("match")), None)
        moy = next((v for k, v in stats.items() if k.startswith("moyenne")), "")
        mm = re.findall(r"\d+(?:[.,]\d+)?", moy)
        tous = [x for x in (parse_match(m) for m in acc.select("div.match")) if x]
        tries = sorted(ordre_lfbb(tous), key=lambda x: (x["date"] or "", x["valide"]), reverse=True)
        valides = [x for x in tries if x["valide"]]
        ignores = [x for x in tous if not x["valide"]]
        compacts = [{"date": x["date"], "points": x["points"], "valide": x["valide"], "exd": x["exclu_descente"],
                     "interclub": x["interclub"], "competition": x["competition"], "tour": x["tour"],
                     "resultat": x["resultat"]} for x in tries]
        pts_d = [x["points"] for x in valides if not x["exclu_descente"]][:20]
        pts = [x["points"] for x in valides][:20]
        out[key] = {"classement": int(classement) if classement is not None else None,
                    "nb_matchs": nb, "matchs_charges": len(valides), "matchs_ignores": len(ignores),
                    "moyenne_montee_lfbb": float(mm[0].replace(",", ".")) if mm else None,
                    "moyenne_descente_lfbb": float(mm[1].replace(",", ".")) if len(mm) > 1 else None,
                    "points": pts, "tous_matchs": compacts, "matchs": valides[:20], "matchs_ignores_detail": ignores,
                    "moyenne_montee_calculee": round(moyenne_montee(pts), 2) if pts else None,
                    "points_descente": pts_d,
                    "moyenne_descente_calculee": round(moyenne_descente(pts_d), 2) if pts_d else None,
                    "complet": (nb is None) or (len(valides) + len(ignores) >= nb)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url"); ap.add_argument("--html"); ap.add_argument("--out", default="rating.json")
    ap.add_argument("--browser", action="store_true", help="(conservé pour compatibilité)")
    a = ap.parse_args()
    if not (a.url or a.html):
        ap.error("Indiquez --url ou --html")
    t0 = time.time()
    html = Path(a.html).read_text(encoding="utf-8", errors="ignore") if a.html else fetch_rating_browser(a.url)
    t1 = time.time()
    data = parse_rating(html)
    if not data:
        raise SystemExit("Aucune discipline trouvée (voir debug_last_rating.html).")
    Path(a.out).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, v in data.items():
        print(k, "classement", v["classement"], "| LFBB", v["moyenne_montee_lfbb"], "-", v["moyenne_descente_lfbb"],
              "| calculé", v["moyenne_montee_calculee"], "(descente", v["moyenne_descente_calculee"], ")", "| matchs", v["matchs_charges"], "/", v["nb_matchs"],
              "| ignorés", v["matchs_ignores"])
    print(f"Temps : chargement {t1 - t0:.1f}s, analyse {time.time() - t1:.2f}s")


if __name__ == "__main__":
    main()

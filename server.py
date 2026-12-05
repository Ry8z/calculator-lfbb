#!/usr/bin/env python3
"""
server.py - Serveur local reliant le calculateur HTML au scraper LFBB.

Lancez :  python server.py   (ou, dans l'application autonome, double-cliquez sur Calculateur-LFBB)
La page s'ouvre automatiquement dans votre navigateur (désactivable : variable LFBB_NO_BROWSER=1).

Variables d'environnement facultatives : PORT (5000 par défaut), LFBB_TTL (cache en secondes, 1800 par défaut,
0 = pas de cache), LFBB_BASE (adresse du site LFBB), LFBB_DATA (dossier de données de l'application autonome),
LFBB_NAV2=0 (n'utilise qu'un seul navigateur : moins de mémoire, profil et matchs chargés l'un après l'autre).
"""
import os, sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    # application autonome : Chromium est soit dans le dossier « navigateur » (macOS), soit embarqué (Windows/Linux)
    _externe = Path(sys.executable).resolve().parent / "navigateur"
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(_externe) if _externe.is_dir() else "0")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

import json, queue, re, threading, time, webbrowser
from concurrent.futures import Future
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from bs4 import BeautifulSoup
import lfbb_scraper as S
import lfbb_rating as R

BASE = os.environ.get("LFBB_BASE", "https://lfbb.tournamentsoftware.com")
HOST, PORT = "127.0.0.1", int(os.environ.get("PORT", "5000"))
RES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))      # fichiers embarqués
PAGE = RES / "calculateur_moyenne_lfbb_manuel.html"
if FROZEN:
    CACHE_DIR = Path(os.environ.get("LFBB_DATA") or (Path.home() / ".calculateur-lfbb")) / "cache"
else:
    CACHE_DIR = Path(__file__).resolve().parent / ".cache_lfbb"
CACHE_VERSION = 7
PREFS_FILE = CACHE_DIR.parent / ("preferences.json" if FROZEN else ".preferences_lfbb.json")
TTL = int(os.environ.get("LFBB_TTL", "1800"))
GUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
INFLIGHT, SEARCH_CACHE, MEM = {}, {}, {}
LOCK = threading.Lock()


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class Navigateur(threading.Thread):
    """Playwright (API synchrone) doit rester dans un seul thread : on lui envoie des tâches."""
    def __init__(self):
        super().__init__(daemon=True)
        self.q = queue.Queue()
        self.start()

    def run(self):
        from playwright.sync_api import sync_playwright
        t0 = time.time()
        try:
            with sync_playwright() as pw:
                browser = R.lancer_navigateur(pw)
                ctx = R.nouveau_contexte(browser)
                log(f"[nav] navigateur prêt en {time.time() - t0:.1f}s")
                while True:
                    func, fut = self.q.get()
                    try:
                        fut.set_result(func(ctx))
                    except Exception as e:
                        fut.set_exception(e)
        except Exception as e:
            log(f"[nav] ERREUR de démarrage du navigateur : {e}")
            while True:
                _func, fut = self.q.get()
                fut.set_exception(RuntimeError(f"Navigateur indisponible : {e}"))

    def submit(self, func):
        fut = Future()
        self.q.put((func, fut))
        return fut


NAV = NAV2 = None


def _file(kind, guid):
    return CACHE_DIR / f"{kind}_v{CACHE_VERSION}_{guid}.json"


def nettoyer_cache():
    if not CACHE_DIR.exists():
        return
    n = 0
    for f in CACHE_DIR.glob("*.json"):
        if f"_v{CACHE_VERSION}_" not in f.name or time.time() - f.stat().st_mtime > max(TTL, 1):
            f.unlink(missing_ok=True)
            n += 1
    if n:
        log(f"[cache] {n} ancien(s) fichier(s) supprimé(s)")


def cache_get(kind, guid):
    if TTL <= 0:
        return None, None
    now = time.time()
    key = (kind, guid)
    if key in MEM and now - MEM[key][0] < TTL:
        return MEM[key][1], now - MEM[key][0]
    f = _file(kind, guid)
    if f.exists() and now - f.stat().st_mtime < TTL:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            MEM[key] = (f.stat().st_mtime, data)
            return data, now - f.stat().st_mtime
        except Exception:
            pass
    return None, None


def cache_put(kind, guid, data):
    MEM[(kind, guid)] = (time.time(), data)
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _file(kind, guid).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        log(f"[cache] écriture impossible : {e}")


def cache_del(kind, guid):
    MEM.pop((kind, guid), None)
    try:
        _file(kind, guid).unlink(missing_ok=True)
    except OSError:
        pass


def vider_cache():
    n = 0
    MEM.clear()
    SEARCH_CACHE.clear()
    if CACHE_DIR.exists():
        for f in CACHE_DIR.glob("*.json"):
            f.unlink(missing_ok=True)
            n += 1
    log(f"[cache] vidé ({n} fichier(s))")
    return n


def tache_profil(guid):
    def f(ctx):
        t0 = time.time()
        page = ctx.new_page()
        try:
            page.goto(f"{BASE}/player-profile/{guid}", wait_until="domcontentloaded", timeout=45000)
            t1 = time.time()
            R.accepter_cookies(page, "h2.media__title--large")
            t2 = time.time()
            html = page.content()
        finally:
            page.close()
        log(f"[profil] navigation {t1 - t0:.1f}s, attente contenu/cookies {t2 - t1:.1f}s, total {time.time() - t0:.1f}s")
        return html
    return f


def tache_rating(guid):
    def f(ctx):
        t0 = time.time()
        page = ctx.new_page()
        try:
            html = R.lire_rating(page, f"{BASE}/player-profile/{guid}/Rating")
        finally:
            page.close()
        t1 = time.time()
        data = R.parse_rating(html)
        if not data:
            raise RuntimeError("Aucune donnée de classement trouvée.")
        out = {"guid": guid, "rating": data}
        cache_put("rating", guid, out)
        log(f"[rating] chargement {t1 - t0:.1f}s, analyse {time.time() - t1:.2f}s, "
            + ", ".join(f"{k}: {v['matchs_charges']} valides/{v['matchs_ignores']} ignorés" for k, v in data.items()))
        return out
    return f


def tache_recherche(affiliation):
    def f(ctx):
        page = ctx.new_page()
        try:
            for url in (f"{BASE}/find/player?q={affiliation}", f"{BASE}/find?q={affiliation}"):
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                if R.accepter_cookies(page, "a[href*='/player-profile/']", timeout_ok=8000):
                    soup = BeautifulSoup(page.content(), "html.parser")
                    for a in soup.select("a[href*='/player-profile/']"):
                        m = GUID_RE.search(a["href"])
                        if m:
                            return m.group(0).lower()
        finally:
            page.close()
        return None
    return f


def resoudre(q):
    q = (q or "").strip()
    m = GUID_RE.search(q)
    if m:
        return m.group(0).lower()
    if re.fullmatch(r"\d{6,10}", q):
        if q not in SEARCH_CACHE:
            t0 = time.time()
            guid = NAV.submit(tache_recherche(q)).result(timeout=90)
            log(f"[recherche] n° {q} -> {guid} en {time.time() - t0:.1f}s")
            if not guid:
                raise ValueError("Joueur introuvable via le numéro d'affiliation. Collez plutôt le lien du profil.")
            SEARCH_CACHE[q] = guid
        return SEARCH_CACHE[q]
    raise ValueError("Entrez le lien du profil LFBB ou un numéro d'affiliation (chiffres uniquement).")


def lancer_rating(guid):
    with LOCK:
        if guid in INFLIGHT:
            return INFLIGHT[guid], True
        fut = (NAV2 or NAV).submit(tache_rating(guid))
        INFLIGHT[guid] = fut
        fut.add_done_callback(lambda _f: INFLIGHT.pop(guid, None))
        return fut, False


def charger_joueur(q, refresh=False):
    guid = resoudre(q)
    if refresh:
        cache_del("profil", guid)
        cache_del("rating", guid)
        log(f"[cache] actualisation demandée pour {guid}")
    data, age = cache_get("profil", guid)
    origine = "cache"
    if data is None:
        origine, age = "direct", 0
        html = NAV.submit(tache_profil(guid)).result(timeout=90)
        if not S.est_valide(html):
            raise RuntimeError("Page reçue invalide (cookiewall ou accès refusé).")
        data = S.build(html, f"{BASE}/player-profile/{guid}")
        if not data.get("nom_complet"):
            raise RuntimeError("Aucun joueur trouvé sur cette page.")
        data["guid"] = data.get("guid") or guid
        cache_put("profil", guid, data)
    if cache_get("rating", guid)[0] is None:
        lancer_rating(guid)
    return data, origine, age


def charger_rating(q, refresh=False):
    guid = resoudre(q)
    if refresh:
        cache_del("rating", guid)
    data, age = cache_get("rating", guid)
    if data is not None:
        return data, "cache", age
    fut, deja = lancer_rating(guid)
    return fut.result(timeout=120), ("prechargement" if deja else "direct"), 0


def lire_prefs():
    try:
        return nettoyer_prefs(json.loads(PREFS_FILE.read_text(encoding="utf-8")))
    except Exception:
        return {"fav": [], "hist": []}


def nettoyer_prefs(d):
    """Ne garde que des entrées simples et bornées (favoris et historique des joueurs)."""
    out = {"fav": [], "hist": []}
    if not isinstance(d, dict):
        return out
    for cle, maxi in (("fav", 100), ("hist", 30)):
        liste = d.get(cle)
        for e in (liste if isinstance(liste, list) else [])[:maxi]:
            if not isinstance(e, dict) or not isinstance(e.get("g"), str) or not e["g"] or len(e["g"]) > 80:
                continue
            cl = e.get("cl") if isinstance(e.get("cl"), dict) else {}
            t = e.get("t")
            out[cle].append({
                "g": e["g"],
                "n": str(e.get("n", ""))[:120],
                "a": str(e.get("a", ""))[:30],
                "c": str(e.get("c", ""))[:120],
                "cl": {k: str(cl[k])[:4] for k in ("S", "D", "M") if cl.get(k) is not None},
                "t": int(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else 0,
            })
    return out


def ecrire_prefs(d):
    PREFS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PREFS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(nettoyer_prefs(d), ensure_ascii=False), encoding="utf-8")
    tmp.replace(PREFS_FILE)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            if PAGE.exists():
                return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            return self._send(404, "Fichier HTML introuvable", "text/plain; charset=utf-8")
        if u.path == "/api/prefs":
            return self._send(200, json.dumps(lire_prefs(), ensure_ascii=False))
        if u.path == "/api/clear":
            return self._send(200, json.dumps({"vide": vider_cache()}))
        routes = {"/api/player": charger_joueur, "/api/rating": charger_rating}
        if u.path in routes:
            qs = parse_qs(u.query)
            q = qs.get("q", [""])[0]
            refresh = qs.get("refresh", ["0"])[0] in ("1", "true", "on")
            t0 = time.time()
            try:
                data, origine, age = routes[u.path](q, refresh)
                duree = round(time.time() - t0, 2)
                log(f"[api] {u.path} : {duree:.1f}s ({origine}{', âge %d s' % age if origine == 'cache' else ''})")
                return self._send(200, json.dumps({**data, "_duree": duree, "_origine": origine,
                                                   "_age": round(age or 0)}, ensure_ascii=False))
            except ValueError as e:
                return self._send(400, json.dumps({"erreur": str(e)}, ensure_ascii=False))
            except Exception as e:
                log(f"[api] {u.path} ERREUR après {time.time() - t0:.1f}s : {e}")
                return self._send(502, json.dumps({"erreur": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        self._send(404, json.dumps({"erreur": "Introuvable"}))

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/prefs":
            return self._send(404, json.dumps({"erreur": "Introuvable"}))
        origine = self.headers.get("Origin")
        if origine and origine != "http://" + (self.headers.get("Host") or ""):
            return self._send(403, json.dumps({"erreur": "Origine refusée"}))
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._send(415, json.dumps({"erreur": "JSON attendu"}))
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > 200_000:
                return self._send(413, json.dumps({"erreur": "Taille invalide"}))
            ecrire_prefs(json.loads(self.rfile.read(n).decode("utf-8")))
            return self._send(200, json.dumps({"ok": True}))
        except (ValueError, UnicodeDecodeError):
            return self._send(400, json.dumps({"erreur": "JSON invalide"}))
        except OSError as e:
            return self._send(500, json.dumps({"erreur": f"Écriture impossible : {e}"}, ensure_ascii=False))

    def log_message(self, fmt, *args):
        pass


def creer_serveur():
    """Essaie le port demandé, puis les 10 suivants s'il est déjà utilisé."""
    for port in range(PORT, PORT + 11):
        try:
            return ThreadingHTTPServer((HOST, port), Handler), port
        except OSError:
            continue
    raise SystemExit(f"Aucun port libre entre {PORT} et {PORT + 10}.")


def main():
    global NAV, NAV2
    nettoyer_cache()
    httpd, port = creer_serveur()
    NAV = Navigateur()
    if os.environ.get("LFBB_NAV2", "1") != "0":
        NAV2 = Navigateur()
    url = f"http://{HOST}:{port}"
    print("=" * 60)
    print(" Calculateur de moyenne LFBB (outil non officiel)")
    print(f" Adresse : {url}")
    print(" La page s'ouvre dans votre navigateur.")
    print(" Laissez cette fenêtre ouverte. Fermez-la pour arrêter.")
    print("=" * 60, flush=True)
    if not os.environ.get("LFBB_NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")


if __name__ == "__main__":
    main()

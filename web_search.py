# -*- coding: utf-8 -*-
"""
Recherche web pour l'IA — 100 % DuckDuckGo, sans clé d'API :
  1. DuckDuckGo Lite (lite.duckduckgo.com) — le plus tolérant, essayé d'abord
  2. DuckDuckGo HTML (html.duckduckgo.com) — page complète
  3. DuckDuckGo Instant Answer (api.duckduckgo.com) — résumé encyclopédique
  4. Jina Reader (r.jina.ai) — convertit n'importe quelle page en markdown lisible
"""

import gzip
import html as htmllib
import io
import json
import re
import threading
import time
import urllib.parse
import urllib.request

from knowledge_base import KnowledgeBase, content_tokens, normalize

DDG_URL = "https://html.duckduckgo.com/html/"
JINA_PREFIX = "https://r.jina.ai/"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def _fetch(url: str, data=None, timeout: float = 12.0) -> str:
    req = urllib.request.Request(
        url, data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,text/plain,*/*",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
            try:
                raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
            except Exception:
                pass
        return raw.decode("utf-8", errors="ignore")


def _decode_ddg_url(href: str) -> str:
    """Les liens DDG passent par /l/?uddg=<url réelle>."""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    qs = urllib.parse.parse_qs(parsed.query)
    if "uddg" in qs:
        return qs["uddg"][0]
    return href


# Protection contre le blocage anti-robot de DuckDuckGo (page « anomaly »)
_DDG_LOCK = threading.Lock()
_DDG_STATE = {"last": 0.0, "cooldown_until": 0.0}
_DDG_MIN_INTERVAL = 1.2      # secondes minimum entre deux requêtes
_DDG_COOLDOWN = 30.0         # pause si DuckDuckGo nous bloque
_SEARCH_CACHE = {}           # requête → (horodatage, résultats)
_SEARCH_TTL = 1800.0
UA_ALT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) "
          "Gecko/20100101 Firefox/128.0")


def _parse_html_results(page: str, max_results: int):
    results = []
    blocks = re.split(r'class="result results_links', page)
    for block in blocks[1:]:
        m_url = re.search(r'class="result__a"[^>]*href="([^"]+)"', block)
        m_title = re.search(r'class="result__a"[^>]*>(.*?)</a>', block, re.S)
        m_snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', block, re.S)
        if not m_url:
            continue
        url = _decode_ddg_url(htmllib.unescape(m_url.group(1)))
        if not url.startswith("http") or "duckduckgo.com/y.js" in url:
            continue  # publicités
        title = re.sub(r"<[^>]+>", "", m_title.group(1)).strip() if m_title else ""
        snippet = re.sub(r"<[^>]+>", "", m_snip.group(1)).strip() if m_snip else ""
        results.append({
            "title": htmllib.unescape(title),
            "url": url,
            "snippet": htmllib.unescape(re.sub(r"\s+", " ", snippet)),
        })
        if len(results) >= max_results:
            break
    return results


def _parse_lite_results(page: str, max_results: int):
    results = []
    links = re.findall(r"<a[^>]+href=\"([^\"]+)\"[^>]*class=['\"]result-link['\"][^>]*>(.*?)</a>",
                       page, re.S)
    snippets = re.findall(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", page, re.S)
    for i, (href, title) in enumerate(links):
        url = _decode_ddg_url(htmllib.unescape(href))
        if not url.startswith("http") or "duckduckgo.com/y.js" in url:
            continue
        snip = re.sub(r"<[^>]+>", "", snippets[i]) if i < len(snippets) else ""
        results.append({"title": htmllib.unescape(re.sub(r"<[^>]+>", "", title)).strip(),
                        "url": url,
                        "snippet": htmllib.unescape(re.sub(r"\s+", " ", snip)).strip()})
        if len(results) >= max_results:
            break
    return results


LITE_URL = "https://lite.duckduckgo.com/lite/"


def _ddg_request(query: str, variant: int) -> str:
    """variant 0 = Lite (GET, tolérant) · variant 1 = HTML (POST, complet)."""
    params = {"q": query, "kl": "fr-fr"}
    if variant == 0:
        url = LITE_URL + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": UA_ALT,
                                                   "Accept-Language": "fr-FR,fr;q=0.9"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    return _fetch(DDG_URL, data=urllib.parse.urlencode(params).encode(), timeout=12)


def search_status():
    """État de la couche DuckDuckGo (pour /api/status)."""
    now = time.time()
    return {
        "moteur": "DuckDuckGo (Lite + HTML + Instant Answer)",
        "en_pause": now < _DDG_STATE["cooldown_until"],
        "reprend_dans_s": max(0, round(_DDG_STATE["cooldown_until"] - now)),
        "cache": len(_SEARCH_CACHE),
    }


def search(query: str, max_results: int = 5):
    """Recherche DuckDuckGo → [{title, url, snippet}, …]"""
    query = (query or "").strip()
    if not query:
        return []
    key = query.lower()
    now = time.time()
    cached = _SEARCH_CACHE.get(key)
    if cached and now - cached[0] < _SEARCH_TTL:
        return cached[1][:max_results]
    if now < _DDG_STATE["cooldown_until"]:
        return []  # DuckDuckGo nous a bloqués récemment : on le laisse respirer
    results, blocked = [], False
    with _DDG_LOCK:
        for variant in (0, 1):
            wait = _DDG_STATE["last"] + _DDG_MIN_INTERVAL - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                page = _ddg_request(query, variant)
            except Exception:
                page = ""
            finally:
                _DDG_STATE["last"] = time.time()
            results = (_parse_lite_results(page, max_results) if variant == 0
                       else _parse_html_results(page, max_results))
            if results:
                blocked = False
                break
            blocked = (not page) or ("anomaly" in page.lower()) or ("captcha" in page.lower())
            if not blocked:
                break  # vraie page sans résultat : inutile d'insister
        if blocked:
            # bloqué sur les deux variantes → pause de sécurité
            _DDG_STATE["cooldown_until"] = time.time() + _DDG_COOLDOWN
    if not results:
        # DuckDuckGo muet ou bloqué : les actualités prennent le relais
        results = news_rss(query, max_results=max_results)
    if results:
        if len(_SEARCH_CACHE) > 300:
            _SEARCH_CACHE.clear()
        _SEARCH_CACHE[key] = (time.time(), results)
    return results


def read_page(url: str, timeout: float = 14.0) -> str:
    """Lit une page via Jina Reader et renvoie le markdown."""
    try:
        text = _fetch(JINA_PREFIX + url, timeout=timeout)
        # En-tête Jina : Title / URL Source / Published / Markdown Content:
        if "Markdown Content:" in text:
            text = text.split("Markdown Content:", 1)[1]
        return text.strip()
    except Exception:
        return ""


# Mots trop courants pour identifier le SUJET d'une recherche
COMMON = set("""faire fait font comment avoir etre aller dire pouvoir vouloir savoir
meilleur meilleure meilleurs bien bon bonne mieux tres plus moins gagne gagner nouveau
nouvelle chose choses gens jour jours annee annees temps fois recette recettes prix
facile simple rapide maison voici voila tout tous cela ceci est sont qui quoi quel
quelle quels quelles dit dire appelle trouve situe""".split())

# Blabla des sites (abonnements, cookies…) : jamais une bonne réponse
BOILERPLATE_RE = re.compile(
    r"abonn|newsletter|cookie|javascript|connectez|inscri|tous droits|droits r[ée]serv|"
    r"politique de confidentialit|publicit|mentions l[ée]gales|ne rater aucun|"
    r"version num[ée]rique|partager sur|se connecter|mot de passe|t[ée]l[ée]chargez l'appli",
    re.I)


LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
HOWTO_Q_RE = re.compile(r"^\s*(?:comment|recette|la recette|les [ée]tapes|tuto)", re.I)
STEPS_HEAD_RE = re.compile(
    r"^#{1,4}\s*(?:pr[ée]paration|[ée]tapes?|instructions?|m[ée]thode|la recette|"
    r"comment (?:faire|pr[ée]parer|proc[ée]der)|d[ée]roulement|marche [àa] suivre)\b.*$",
    re.I | re.M)


def _is_nav(p: str) -> bool:
    """Menus, fils d'Ariane, listes de liens : du texte sans contenu."""
    links = LINK_RE.findall(p)
    rest = LINK_RE.sub("", p).strip(" .-*|>0123456789\n\t")
    return len(links) >= 2 and len(rest) < 40


def _steps_excerpt(markdown: str, max_len: int = 700) -> str:
    """Pour un tutoriel/recette : les paragraphes qui suivent « Préparation », « Étapes »…"""
    m = STEPS_HEAD_RE.search(markdown)
    if not m:
        return ""
    out = []
    for p in re.split(r"\n\s*\n", markdown[m.end():]):
        p = p.strip()
        if not p:
            continue
        if p.startswith("#") and out:
            break  # section suivante
        if p.startswith(("!", "[!", "*", "-")) or _is_nav(p) or len(p) < 30 \
                or re.match(r"(?i)^(?:temps|dur[ée]e|cuisson|repos|difficult|co[uû]t)", p):
            continue
        out.append(LINK_RE.sub(r"\1", p))
        if sum(len(x) for x in out) >= max_len:
            break
    text = re.sub(r"\s+", " ", " ".join(out)).strip()
    if len(text) > max_len:
        cut = text[:max_len]
        stop = max(cut.rfind(". "), cut.rfind("! "))
        text = cut[:stop + 1] if stop > 200 else cut.rstrip() + "…"
    return text if len(text) >= 80 else ""


def _score(q_toks, text: str) -> float:
    """Pertinence pondérée : le sujet (mot rare) compte plus que « faire », « comment »…"""
    t_toks = set(content_tokens(re.sub(r"\]\([^)]*\)", "]", text)))
    if not q_toks or not t_toks:
        return 0.0
    w = lambda tok: 0.3 if tok in COMMON else 1.0
    score = sum(w(t) for t in q_toks & t_toks) / sum(w(t) for t in q_toks)
    rare = {t for t in q_toks if t not in COMMON}
    if rare and not (rare & t_toks):
        score *= 0.2  # le sujet principal est absent → hors-sujet
    return score


def _best_excerpt(markdown: str, query: str, max_len: int = 600) -> str:
    """Extrait le paragraphe le plus proche de la requête."""
    q_toks = set(content_tokens(query))
    if not q_toks:
        q_toks = set(normalize(query).split())
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[A-Z#*])", markdown)
                  if len(p.strip()) > 60]
    best, best_score = "", -1.0
    for p in paragraphs:
        # ignorer les blocs de liens/images et le blabla des sites
        if p.count("](") > 4 or p.startswith("!") or p.startswith("[!"):
            continue
        if BOILERPLATE_RE.search(p) and len(p) < 500 or _is_nav(p):
            continue
        overlap = _score(q_toks, p)
        if overlap <= 0:
            continue
        # légère préférence pour les paragraphes de taille raisonnable
        length_bonus = min(len(p), 800) / 800 * 0.1
        score = overlap + length_bonus
        if score > best_score:
            best, best_score = p, score
    if not best:
        return ""
    best = re.sub(r"\s+", " ", best).strip()
    if len(best) > max_len:
        cut = best[:max_len]
        stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        best = cut[:stop + 1] if stop > 200 else cut.rstrip() + "…"
    return best


def web_answer(query: str):
    """
    Pipeline complet : DuckDuckGo → lecture Jina Reader → extrait pertinent.
    Renvoie {answer, title, url} ou None.
    """
    query = (query or "").strip()
    if len(content_tokens(query)) < 1:
        return None
    hits = search(query, max_results=5)
    if not hits:
        # Recherche classique indisponible (CAPTCHA…) → API officielle DuckDuckGo
        return _instant_fallback(query)

    q_toks = set(content_tokens(query))
    best, best_score = None, -1.0

    def consider(text, hit, bonus=0.0):
        nonlocal best, best_score
        if not text or BOILERPLATE_RE.search(text) and len(text) < 300:
            return
        sc = _score(q_toks, text) + bonus
        if sc > best_score:
            best_score = sc
            best = {"answer": text, "title": hit["title"], "url": hit["url"]}

    # Les extraits DuckDuckGo (gratuits, déjà ciblés) sont aussi candidats
    for hit in hits:
        consider(hit.get("snippet", ""), hit)
    # Lecture complète des 2 premiers résultats (Jina Reader)
    howto = bool(HOWTO_Q_RE.match(query))
    for hit in hits[:2]:
        markdown = read_page(hit["url"])
        if markdown and len(markdown) >= 120:
            if howto:
                steps = _steps_excerpt(markdown)
                if steps:
                    # tutoriel trouvé : les étapes priment sur tout le reste
                    best = {"answer": steps, "title": hit["title"], "url": hit["url"]}
                    best_score = 1.0
                    break
            consider(_best_excerpt(markdown, query), hit, bonus=0.05)
        if best_score >= 0.9:
            break
    if best is None or best_score < 0.15:
        return None
    best["score"] = round(min(best_score, 1.0), 3)
    return best


# ---------------------------------------------------------------------------
# Repli : API officielle « Instant Answer » de DuckDuckGo (jamais de CAPTCHA)
# ---------------------------------------------------------------------------
IA_URL = "https://api.duckduckgo.com/"
HOWTO_STRIP_RE = re.compile(
    r"^\s*(?:comment\s+(?:faire|préparer|preparer|cuisiner|fabriquer|réussir|reussir|"
    r"on\s+fait|fait[-\s]on|se\s+fait|on\s+prépare|on\s+prepare)|"
    r"(?:la\s+)?recette\s+(?:de|du|des|d')|les\s+[ée]tapes\s+pour)\s+", re.I)


def instant_answer(query: str):
    """Résumé encyclopédique DuckDuckGo → {answer, title, url} ou None."""
    try:
        url = IA_URL + "?" + urllib.parse.urlencode(
            {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1, "kl": "fr-fr"})
        data = json.loads(_fetch(url, timeout=8) or "{}")
    except Exception:
        return None
    text = (data.get("AbstractText") or data.get("Answer") or data.get("Definition") or "")
    text = re.sub(r"\s+", " ", str(text)).strip()
    if len(text) < 20:
        return None
    src = data.get("AbstractURL") or data.get("DefinitionURL") or \
        "https://duckduckgo.com/?q=" + urllib.parse.quote(query)
    return {"answer": text, "title": data.get("Heading") or query, "url": src}


def _instant_fallback(query: str):
    q_toks = set(content_tokens(query))
    subject = KnowledgeBase._clean_query(HOWTO_STRIP_RE.sub("", query))
    tried = []
    for cand in (query, subject):
        if not cand or cand.lower() in tried:
            continue
        tried.append(cand.lower())
        ia = instant_answer(cand)
        if not ia:
            continue
        # Jina Reader lit la source pour un extrait plus précis (étapes d'une recette…)
        if ia["url"].startswith("http") and "duckduckgo.com" not in ia["url"]:
            md = read_page(ia["url"])
            if md:
                if HOWTO_Q_RE.match(query):
                    steps = _steps_excerpt(md)
                    if steps:
                        return {**ia, "answer": steps, "score": 0.9}
                ex = _best_excerpt(md, query)
                if ex and _score(q_toks, ex) > _score(q_toks, ia["answer"]):
                    ia = {**ia, "answer": ex}
        sc = _score(q_toks, ia["answer"])
        if sc >= 0.15:
            return {**ia, "score": round(min(sc, 1.0), 3)}
    return None


# ---------------------------------------------------------------------------
# Météo en direct (wttr.in, sans clé)
# ---------------------------------------------------------------------------
def weather(city: str):
    """Météo actuelle + prévisions de demain → {answer, title, url} ou None."""
    city = (city or "").strip()
    if not city:
        return None
    try:
        url = "https://wttr.in/" + urllib.parse.quote(city) + "?format=j1&lang=fr"
        req = urllib.request.Request(url, headers={"User-Agent": "curl/8.5",
                                                   "Accept-Language": "fr"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        cur = data["current_condition"][0]
    except Exception:
        return None

    def fr(block):
        return ((block.get("lang_fr") or [{}])[0].get("value")
                or (block.get("weatherDesc") or [{}])[0].get("value") or "").strip()

    area = (data.get("nearest_area") or [{}])[0]
    country = ((area.get("country") or [{}])[0].get("value") or "").replace("Cote", "Côte")
    name = city[:1].upper() + city[1:]
    where = f"{name} ({country})" if country else name
    lines = [f"🌡️ Météo à {where} : {fr(cur).lower()}, {cur.get('temp_C')} °C "
             f"(ressenti {cur.get('FeelsLikeC')} °C)",
             f"💧 Humidité {cur.get('humidity')} % · 💨 Vent {cur.get('windspeedKmph')} km/h"]
    days = data.get("weather") or []
    if days:
        lines.append(f"📅 Aujourd'hui : de {days[0].get('mintempC')} à {days[0].get('maxtempC')} °C")
    if len(days) > 1:
        hourly = days[1].get("hourly") or []
        noon = hourly[4] if len(hourly) > 4 else (hourly[0] if hourly else {})
        rain = noon.get("chanceofrain")
        desc = fr(noon).lower() if noon else ""
        lines.append(f"🔮 Demain : de {days[1].get('mintempC')} à {days[1].get('maxtempC')} °C"
                     + (f", {desc}" if desc else "")
                     + (f" (risque de pluie {rain} %)" if rain not in (None, "") else ""))
    return {"answer": "\n".join(lines), "title": f"wttr.in — {name}",
            "url": "https://wttr.in/" + urllib.parse.quote(city)}

# ---------------------------------------------------------------------------
# Secours : Google Actualités (RSS). Aucune clé, aucune limite connue.
# Utilisé quand DuckDuckGo nous bloque (page « anomaly »).
# ---------------------------------------------------------------------------
_NEWS_CACHE = {}


def news_rss(query: str, max_results: int = 5, langue: str = "fr"):
    """Dernières actualités pour une requête → [{title, url, snippet, date}]."""
    import xml.etree.ElementTree as ET
    query = (query or "").strip()
    if not query:
        return []
    cle = (query.lower(), langue)
    maintenant = time.time()
    if cle in _NEWS_CACHE and maintenant - _NEWS_CACHE[cle][0] < 900:
        return _NEWS_CACHE[cle][1][:max_results]
    if langue == "fr":
        url = ("https://news.google.com/rss/search?q=%s&hl=fr&gl=FR&ceid=FR:fr"
               % urllib.parse.quote(query))
    else:
        url = ("https://news.google.com/rss/search?q=%s&hl=en-US&gl=US&ceid=US:en"
               % urllib.parse.quote(query))
    try:
        page = _fetch(url, timeout=15)
        racine = ET.fromstring(page)
    except Exception:
        return []
    sorties = []
    for item in racine.iter("item"):
        titre = (item.findtext("title") or "").strip()
        lien = (item.findtext("link") or "").strip()
        date = (item.findtext("pubDate") or "").strip()
        resume = (item.findtext("description") or "").strip()
        resume = re.sub(r"<[^>]+>", " ", resume)
        resume = re.sub(r"\s+", " ", resume)[:300]
        if titre and lien:
            sorties.append({"title": titre, "url": lien,
                            "snippet": (resume or titre)[:300], "date": date})
    if sorties:
        _NEWS_CACHE[cle] = (maintenant, sorties)
    return sorties[:max_results]

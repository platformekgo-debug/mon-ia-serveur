# -*- coding: utf-8 -*-
"""
RÉPONSES EN LIGNE — répondre à n'importe quelle question, sans clé d'API.

Chaîne de sources, de la plus fiable à la plus large :
  1. Traduction (MyMemory, gratuit)          → « comment dit-on merci en anglais »
  2. Wikipédia (résumé exact puis recherche) → « qui est X », « c'est quoi X »
  3. DuckDuckGo Instant Answer               → définitions, résumés
  4. DuckDuckGo + Jina Reader (web_search)   → le reste

Toutes les fonctions renvoient un dict {answer, source, url, score} ou None.
Chaque résultat jugé fiable est ensuite mémorisé par self_trainer.py.
"""

import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import concurrent.futures

import web_search
from knowledge_base import content_tokens, normalize

USER_AGENT = ("MonIA-Assistant/1.3 (http://localhost:8765; contact@mon-ia.local) "
              "Python-urllib/3")
WIKI_API = "https://fr.wikipedia.org/w/api.php"
WIKI_REST = "https://fr.wikipedia.org/api/rest_v1/page/summary/"
MYMEMORY = "https://api.mymemory.translated.net/get"

# ---------------------------------------------------------------- outils

BUDGET = 10.0         # secondes maximum pour une question inconnue


_POOL = concurrent.futures.ThreadPoolExecutor(max_workers=4, thread_name_prefix="online")


def _with_timeout(fn, secs, *args, **kwargs):
    """Exécute fn en laissant tomber au-delà de `secs` (jamais de blocage)."""
    try:
        return _POOL.submit(fn, *args, **kwargs).result(timeout=max(0.5, secs))
    except Exception:
        return None


def _deadline(budget=BUDGET):
    return time.monotonic() + budget


def _out_of_time(deadline):
    return deadline is not None and time.monotonic() > deadline


# --- état du réseau : quand ça bloque, on arrête d'insister un moment ---
_NET = {"fails": 0, "blocked_until": 0.0, "silenced": 0, "last_msg": 0.0}


def net_blocked():
    return time.time() < _NET["blocked_until"]


def _mark_ok():
    _NET["fails"] = 0


def _mark_fail(code=None):
    """Compte les échecs ; après 4 d'affilée, on se met en pause."""
    _NET["fails"] += 1
    wait = 60 if _NET["fails"] >= 4 else 0
    if _NET["fails"] >= 8:
        wait = 180
    if wait:
        _NET["blocked_until"] = time.time() + wait
        if _NET["fails"] % 8 == 1:
            print(f"[en-ligne] Wikipédia ne répond pas bien ({code or 'réseau'}) : "
                  f"je fais une pause de {wait} s et je réessaierai.")
    else:
        # journal très discret : une ligne toutes les 20 tentatives
        _NET["silenced"] += 1
        if _NET["silenced"] % 20 == 1:
            print(f"[en-ligne] quelques requêtes ont échoué (réseau lent ou Wikipédia occupé) — "
                  f"je réessaierai plus tard.")


def _http_json(url, timeout=8.0, tries=1, quiet=False):
    if net_blocked():
        return None
    last = None
    code = None
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                  "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
                _mark_ok()
                return data
        except urllib.error.HTTPError as e:
            last, code = e, e.code
            if e.code in (429, 503) and attempt == 0:
                try:
                    pause = min(float(e.headers.get("Retry-After") or 3), 8.0)
                except Exception:
                    pause = 3.0
                time.sleep(pause)
                continue
            break
        except Exception as e:      # URLError, délai dépassé, JSON…
            last = e
            code = type(e).__name__
            break
    _mark_fail(code)
    return None


def _strip_caps(t):
    """« THANKS » → « thanks » : une réponse de traduction ne crie pas."""
    t = (t or "").strip()
    if t.isupper() and len(t) > 1:
        return t.lower()
    return t


def _strip_html(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", t or "")).strip()


MOTS_COURANTS = set("""quel quelle quels quelles est sont etait etaient fois prix trop tres bien
plus moins pour avec dans chez vers sous sur par entre donc alors apres avant depuis pendant
comment pourquoi quand combien quoi qui que dont ou quand fait faire faire peut peut-on dit
dire sais savoir connais connaitre parle parler donne donner cherche trouver explique expliquer
merci bonjour salut stp svp the and for with from what who how why when where which""".split())


def looks_like_gibberish(text):
    """Filtre les frappes au hasard (« xyzabc », « qsdflmkj »), pas les mots réels."""
    raw = normalize(text).split()
    if any(w in MOTS_COURANTS for w in raw):
        return False
    words = [w for w in raw if len(w) >= 3]
    if not words:
        return True
    for w in words:
        vowels = sum(c in "aeiouy" for c in w)
        if len(w) >= 4 and vowels == 0:
            return True
        if len(w) >= 5 and vowels / len(w) < 0.2:
            return True
        if re.search(r"[bcdfghjklmnpqrstvwxz]{5,}", w):
            return True
    return False


# ---------------------------------------------------------------- 1. traduction

LANGS = {
    "anglais": "en", "english": "en", "espagnol": "es", "allemand": "de",
    "italien": "it", "portugais": "pt", "arabe": "ar", "chinois": "zh-CN",
    "japonais": "ja", "russe": "ru", "neerlandais": "nl", "néerlandais": "nl",
    "turc": "tr", "hindi": "hi", "coreen": "ko", "coréen": "ko",
    "swahili": "sw", "dioula": "dyu", "bambara": "bm", "wolof": "wo",
    "haoussa": "ha", "lingala": "ln", "espagnole": "es",
}

TRAD_RE = re.compile(
    r"(?:comment\s+(?:dit|se\s+dit|on\s+dit|se\s+traduit|traduit)[-\s]?on|"
    r"comment\s+on\s+dit|comment\s+dire|traduis|traduire|traduction\s+de|"
    r"dis[- ]moi\s+comment\s+(?:on\s+)?dit)\s+(?:le\s+|la\s+|les\s+|l'|un\s+|une\s+)?"
    r"(?P<txt>.+?)\s+en\s+(?P<lang>[A-Za-zÀ-ÿ\-]+)", re.I)


GOOGLE_T = ("https://translate.googleapis.com/translate_a/single"
            "?client=gtx&dt=t&sl={src}&tl={dest}&q=")


def _google_translate(text, dest, src="fr"):
    data = _http_json(GOOGLE_T.format(src=src, dest=dest)
                      + urllib.parse.quote(text), timeout=8, tries=1)
    try:
        chunks = data[0] if isinstance(data, list) else None
        out = "".join(c[0] for c in chunks if c and c[0])
    except Exception:
        return None
    return out.strip() or None


def translate(text, dest, src="fr"):
    out = _google_translate(text, dest, src)
    if out:
        return out
    url = (MYMEMORY + "?q=" + urllib.parse.quote(text) + "&langpair="
           + urllib.parse.quote(f"{src}|{dest}"))
    data = _http_json(url, timeout=9)
    if not data:
        return None
    tr = ((data.get("responseData") or {}).get("translatedText") or "").strip()
    if not tr or data.get("responseStatus") not in (200, "200"):
        return None
    low = tr.lower()
    if "quota" in low or "my memory" in low or "invalid" in low:
        return None
    return tr


def _translation_answer(question):
    m = TRAD_RE.search(question)
    if not m:
        return None
    txt = m.group("txt").strip(" ?.!…« »\"'")
    lang_name = normalize(m.group("lang")).strip()
    code = LANGS.get(lang_name)
    if not code or not txt:
        return None
    tr = translate(txt, code)
    if not tr:
        return None
    return {"answer": f"« {txt} » se dit « {tr} » en {m.group('lang').lower()}.",
            "source": "MyMemory (traduction)", "score": 0.9,
            "url": "https://mymemory.translated.net/"}


# ---------------------------------------------------------------- 2. Wikipédia
# Termes techniques anglais → article français correspondant
GLOSSAIRE = {
    "overfitting": "surapprentissage", "underfitting": "sous-apprentissage",
    "machine learning": "apprentissage automatique", "deep learning": "apprentissage profond",
    "neural network": "réseau de neurones artificiels", "reinforcement learning": "apprentissage par renforcement",
    "supervised learning": "apprentissage supervisé", "unsupervised learning": "apprentissage non supervisé",
    "gradient descent": "descente de gradient", "backpropagation": "rétropropagation du gradient",
    "loss function": "fonction de perte", "batch normalization": "normalisation par lots",
    "dropout": "dropout (réseau de neurones)", "big data": "mégadonnées",
    "cloud computing": "informatique en nuage", "blockchain": "chaîne de blocs",
    "bitcoin": "bitcoin", "ethereum": "ethereum", "ransomware": "rançongiciel",
    "phishing": "hameçonnage", "firewall": "pare-feu", "malware": "logiciel malveillant",
    "open source": "logiciel libre", "code source": "code source", "framework": "framework",
    "token": "jeton (informatique)", "prompt": "prompt (intelligence artificielle)",
    "fine-tuning": "ajustement fin", "embedding": "plongement lexical",
    "dataset": "jeu de données", "benchmark": "benchmark", "GPU": "processeur graphique",
    "CPU": "processeur central", "RAM": "mémoire vive", "SSD": "solid-state drive",
    "URL": "uniform resource locator", "DNS": "domain name system",
    "VPN": "réseau privé virtuel", "cookie": "cookie (informatique)",
    "smartphone": "smartphone", "streaming": "streaming", "startup": "start-up",
    "e-commerce": "commerce électronique", "chatbot": "agent conversationnel",
    "wearable": "objet connecté portable", "drone": "drone", "GPS": "global positioning system",
    "laser": "laser", "radar": "radar", "software": "logiciel", "hardware": "matériel informatique",
}

# Mots qui appellent une réponse précise (une invention, une date, un lieu…)
KNOWN_KEYWORDS = ("invent", "découvr", "decouvr", "créé", "cree", "fond", "écrit", "ecrit",
                  "composé", "compose", "réalisé", "realise", "peint", "construit", "gagné",
                  "gagne", "dirig", "mort", "né ", "naissance", "indépendan", "independan",
                  "capitale", "monnaie", "population", "mesure", "dure", "combien", "pourquoi",
                  "comment", "définition", "signifie", "veut dire")

TIME_Q_RE = re.compile(r"^\s*(?:quand|en\s+quelle\s+ann[ée]e|à\s+quelle\s+date|quelle\s+ann[ée]e|"
                       r"en\s+quelle\s+date|a\s+quelle\s+date)\b(.*)$", re.I)

_NEGATIVE = {"film", "album", "chanson", "groupe", "série", "serie", "commune",
             "homonymie", "patronyme", "prénom", "prenom", "navire", "station"}


def _is_homonymie(txt):
    return bool(re.match(r"^\s*(?:le terme|cette page|\S+\s+peut\s+d[ée]signer|"
                         r"\S+\s+d[ée]signe|page\s+d'homonymie)", txt or "", re.I))


def _page(title, extract, fallback_url=None):
    url = fallback_url or ("https://fr.wikipedia.org/wiki/"
                           + urllib.parse.quote((title or "").replace(" ", "_")))
    return (title, extract, url)


def _rest_summary(title):
    """Résumé Wikipédia par le titre exact (REST API), None si homonymie/absent."""
    if net_blocked():
        return None
    d = _http_json(WIKI_REST + urllib.parse.quote(title.replace(" ", "_")), timeout=7)
    if not isinstance(d, dict) or not d.get("extract"):
        return None
    if d.get("type") == "disambiguation" or _is_homonymie(d["extract"]):
        return None
    ti = d.get("title") or title
    return _page(ti, d["extract"],
                 (d.get("content_urls") or {}).get("desktop", {}).get("page"))


def _search_extract(term, must_start=False, min_len=40):
    """Cherche un article par mot-clé et renvoie (titre, intro, url)."""
    d = _http_json(WIKI_API + "?action=query&list=search&format=json&srlimit=5&srsearch="
                   + urllib.parse.quote(term), timeout=7)
    hits = ((d or {}).get("query") or {}).get("search", [])
    if must_start:
        n = normalize(term)
        hits = sorted(hits, key=lambda h: 0 if normalize(h["title"]).startswith(n) else 1)
    for hit in hits[:3]:
        t = hit["title"]
        dd = _http_json(WIKI_API + "?action=query&format=json&prop=extracts&exintro=1"
                        "&explaintext=1&redirects=1&titles=" + urllib.parse.quote(t))
        for p in ((dd or {}).get("query") or {}).get("pages", {}).values():
            ex = (p.get("extract") or "").strip()
            if len(ex) >= min_len and not _is_homonymie(ex):
                ti = p.get("title") or t
                return _page(ti, ex)
    return None


DOMAINES = ((("chimie", "acide", "base", "molecule", "molécule", "atome", "reaction",
              "réaction", "oxydation", "composé"), "chimie"),
            (("guerre", "bataille", "traite", "revolution", "révolution", "empire",
              "royaume"), "histoire"),
            (("film", "acteur", "actrice", "realisateur", "réalisateur", "chanson",
              "album", "groupe", "serie", "série", "musique"), "art"))


def _wiki_summary(query, strict=True):
    """Résumé Wikipédia : page exacte, sinon page du domaine, sinon recherche vérifiée."""
    q = (query or "").strip()
    if not q:
        return None
    # « c'est quoi la rouille » → « rouille »
    if re.match(r"^(?:c'?est\s+quoi|qu'?est[-\s]ce\s+que?|qui\s+est|qui\s+sont|"
                r"quel\s+est|quelle\s+est|d[ée]finition\s+de|parle[-\s]?moi\s+de)\s+",
                q, re.I):
        from knowledge_base import KnowledgeBase
        q = KnowledgeBase._clean_query(q)
    low = q.lower()
    mapped = False
    for en, fr in GLOSSAIRE.items():
        if en.lower() in low:
            q = re.sub(re.escape(en), fr, q, flags=re.I)
            low = q.lower()
            mapped = True
            break
    q = re.sub(r"^(?:une|un|les|le|la|des|du|de\s+la|de\s+l'|d'|l')\s*", "", q.strip(),
               flags=re.I) or q
    low = q.lower()

    domain = next((d for mots, d in DOMAINES
                   if any(re.search(r"\b" + re.escape(m) + r"\b", low) for m in mots)), None)
    base_q = re.sub(r"\s+(?:en|de|du|dans)\s+.*$", "", q).strip()

    page = None
    # 1) le domaine nommé dans la question : « base en chimie » → Base (chimie)
    if domain:
        for cand in (f"{base_q} ({domain})", base_q):
            page = _rest_summary(cand)
            if page:
                break
        if not page:
            page = _search_extract(f"intitle:{base_q} {domain}", must_start=False)
    # 2) page au titre exact
    if not page:
        page = _rest_summary(q)
    # 3) recherche classique avec vérification du titre
    if not page:
        q_toks = set(content_tokens(q))
        d = _http_json(WIKI_API + "?action=query&list=search&format=json&srlimit=4&srsearch="
                       + urllib.parse.quote(q))
        hits = ((d or {}).get("query") or {}).get("search", [])
        nq = normalize(q)

        def _rank(h):
            t = h["title"]
            nt = normalize(t)
            if "(" in t and (nt == nq or nt.startswith(nq)):
                return 0          # « Rouille (oxyde) » avant « Rouillé »
            if t.lower() != q.lower() and t.lower().startswith(q.lower()) \
                    and not t.lower()[len(q.lower()):].startswith(" ("):
                return 3          # « Rouillé » (autre mot) ne doit pas passer devant
            if h["title"].lower() == q.lower():
                return 0.5
            if nt == nq:
                return 0.7
            if nt.startswith(nq):
                return 1
            return 2 if not nq.startswith(nt) else 1.5

        hits.sort(key=_rank)
        for hit in hits[:3]:
            t_toks = set(content_tokens(hit["title"]))
            if strict and q_toks and t_toks and not (q_toks & t_toks):
                continue
            if t_toks & _NEGATIVE and not (q_toks & _NEGATIVE):
                continue
            # « Rouillé » (la commune) ne doit pas répondre à « rouille »
            tl = hit["title"].lower()
            if tl.startswith(low) and tl != low and not tl[len(low):].startswith(" ("):
                continue
            if nq and normalize(hit["title"]).startswith(nq) and \
                    len(normalize(hit["title"])) > len(nq) + 2 and "(" not in hit["title"]:
                continue        # « Acide 2,3-dimercapto… » pour « acide »
            page = _search_extract(hit["title"])
            if page:
                break
    if not page:
        return None

    title, extract, url = page
    extract = re.sub(r"\s+", " ", extract).strip()
    extract = re.sub(r"\[[^\]]{1,40}\]", "", extract)
    extract = re.sub(r"\s*\([^()]{90,}\)", "", extract)
    extract = re.sub(r"\s{2,}", " ", extract).strip()
    if len(extract) > 700:
        cut = extract[:700]
        dot = cut.rfind(". ")
        extract = cut[:dot + 1] if dot > 300 else cut.rstrip() + "…"
    q_toks = set(content_tokens(q))
    t_toks = set(content_tokens(title))
    overlap = len(q_toks & t_toks) / max(1, len(t_toks)) if t_toks else 0
    score = 0.88 if (overlap > 0 or mapped) else 0.5
    return {"answer": extract, "source": f"Wikipédia — {title}",
            "url": url, "score": score, "title": title}


def _when_answer(question):
    """« quand l'Égypte a-t-elle été indépendante ? » → phrase contenant l'année."""
    from knowledge_base import KnowledgeBase
    m = TIME_Q_RE.match(question.strip())
    if not m:
        return None
    rest_raw = m.group(1)
    rest = m.group(1)
    rest = re.sub(r"\b(?:est[- ]ce|a[- ]t[- ](?:il|elle)|ont[- ]ils|ont[- ]elles|s'?est|se\s+sont|"
                  r"a[- ]t[- ]on|ont[- ]elles|a|ont|est|sont|ete|ete\s+ete|être|etait|étaient|"
                  r"eu\s+lieu|lieu|été|etaient|d[ée]but[ée]?|commenc[ée]?|termin[ée]?|finie?|"
                  r"tomb[ée]?|fond[ée]?|cr[ée][ée]?|invent[ée]?|d[ée]couvert[ée]?|mort[e]?|n[ée]e?|"
                  r"ind[ée]pendan(?:t|te)?|mort|a\s+eu)\b", " ", rest, flags=re.I)
    rest = re.sub(r"\s+", " ", rest).strip(" ?.!'’")
    if len(rest) < 3:
        return None
    try:
        w = KnowledgeBase("")._clean_query(rest)  # ne sert qu'à nettoyer
    except Exception:
        w = rest
    # 1) un article dédié à l'événement (« indépendance du Mali ») s'il existe
    m2 = re.search(r"(ind[ée]pendance|cr[ée]ation|fondation|invention|mort|d[ée]c[èe]s|"
                   r"naissance|abolition|bataille|attentat|r[ée]volution|trait[ée])", rest, re.I)
    titre_evt = None
    if m2:
        evt = m2.group(1).lower()
        paysmo = re.sub(r"\b(?:d[eu]\s+la|de\s+la|de\s+l'|du|des|de|le|la|les|l')\b", " ",
                        rest, flags=re.I).strip()
        try:
            r = _http_json(WIKI_API + "?action=query&list=search&format=json&srlimit=3&srsearch="
                           + urllib.parse.quote(f"{evt} {paysmo}"), timeout=7)
            for hit in ((r or {}).get("query") or {}).get("search", [])[:2]:
                t = normalize(hit["title"])
                if evt[:6] in t and any(w in t for w in normalize(paysmo).split()):
                    titre_evt = hit["title"]
                    break
        except Exception:
            titre_evt = None
    base = _wiki_article(titre_evt, strict=False) if titre_evt else None
    if not base:
        base = _wiki_article(rest, strict=False)
    if not base:
        return None
    title, full, url = base
    key = set(content_tokens(rest))
    # Le mot de la question impose le type de phrase cherchée
    REQ = [
        (r"ind[ée]pendan", ["independan"]),
        (r"mort|d[ée]c[èe]s|d[ée]c[ée]d|meurt|assassin|tu[ée]", ["mort", "deces", "decede", "meurt", "assassin", "tue"]),
        (r"cr[ée][ée]?|fond[ée]?|inaugur|lance|sorti", ["cre", "cree", "creation", "fond", "inaugur", "lance"]),
        (r"invent|d[ée]couvert", ["invent", "decouvr"]),
        (r"abol", ["abol"]),
        (r"naiss|n[ée]e?\b", ["naissance", "nait", "ne le"]),
        (r"fin\b|chute|tomb|s'?ach[èe]ve", ["chute", "fin", "tomb", "acheve", "dissous", "dispar"]),
        (r"d[ée]but|commenc", ["debut", "commenc", "cree", "lance", "inaugur"]),
        (r"bataille|guerre", ["bataille", "guerre", "conflit"]),
        (r"attentat", ["attentat"]),
        (r"[ée]lu|nomm|devenu|devient", ["elu", "nomm", "devenu", "devient"]),
    ]
    required = []
    for pattern, words in REQ:
        if re.search(pattern, rest_raw, re.I):
            required = words
            break

    # On ne garde que les phrases utiles (pas les titres de section)
    full = re.sub(r"(?m)^=+.*$", " ", full)
    full = re.sub(r"\s{2,}", " ", full)
    best = None
    for sentence in re.split(r"(?<=[.!?])\s+", full):
        dates = list(re.finditer(r"\b1[0-9]{3}\b|\b20[0-9]{2}\b", sentence))
        if not dates:
            continue
        low_s = normalize(sentence)
        if required and not any(w in low_s for w in required):
            continue
        low_s0 = normalize(sentence)
        if re.search(r"\b(?:black camera|institut imagine|manifeste|editions?|presses? universitaires|"
                     r"voir aussi|bibliographie|notes et references|ouvrage|isbn)\b", low_s0) \
                or sentence.count(",") >= 6:
            continue
        toks = set(content_tokens(sentence))
        score = sum(1 for k in key if any(t.startswith(k[:6]) for t in toks))
        if re.search(r"\b1[0-9]{3}\s*[-–—]\s*(?:1[0-9]{3}|20[0-9]{2})\b", sentence):
            score -= 2.0          # « (1909-1972) » : dates de naissance et de mort
        hits = [w for w in (required or ["independan"]) if w in low_s]
        score += 2.0 * len(hits)
        if hits:
            pos = low_s.find(hits[0])
            # La date doit suivre le mot-clé de près : c'est ainsi qu'on écrit une date
            after = [d.start() for d in dates if 0 <= d.start() - pos <= 60]
            if not after:
                continue
            score += 3.0 + 2.0 / (1 + (after[0] - pos) / 25.0)
            # La date est souvent en fin de phrase : « le 6 mars 1957 »
            prose = sentence[dates[0].start():]
            if not re.search(r"\b(?:jusqu|avant|apres|après|cree en|creé en|ne en|né en|"
                             r"de 1|depuis 1|vers 1|environ)\b", normalize(prose)):
                score += 1.5
        if best is None or score > best[0]:
            best = (score, sentence.strip())
    if not best:
        return None
    sentence = best[1]
    if len(sentence) > 320:
        sentence = sentence[:320].rsplit(" ", 1)[0] + "…"
    return {"answer": sentence, "source": f"Wikipédia — {title}",
            "url": url, "score": 0.8, "title": title}


_Q1, _Q2, _Q3 = chr(39), chr(39) * 2, chr(39) * 3
MONNAIE_Q_RE = re.compile(r"\b(?:monnaie|devise)\b", re.I)
DEVISES = ("franc", "dollar", "euro", "livre", "yen", "yuan", "roupie", "naira", "cedi",
           "dirham", "dinar", "rand", "rouble", "réal", "peso", "couronne", "zloty",
           "shilling", "birr", "dalasi", "escudo", "ouguiya", "ariary", "riyal", "lire",
           "kwacha", "leu", "lev", "forint", "kyat", "baht", "ringgit", "rupiah", "taka")


def _monnaie_answer(question):
    """« quelle est la monnaie du Ghana ? » → phrase de l'article qui la nomme."""
    m = re.search(r"(?:monnaie|devise)\s+(?:de\s+la\s+|du\s+|des\s+|de\s+l'|de\s+|d')"
                  r"(.+?)\s*[?!.]*$", question.strip(), re.I)
    if not m:
        return None
    pays = m.group(1).strip()
    base = _wiki_article(pays)
    if not base:
        return None
    title, full, url = base
    # 1) l'infobox de l'article : le champ « monnaie » y est explicite
    try:
        wt = _http_json(WIKI_API + "?action=parse&format=json&prop=wikitext&page="
                        + urllib.parse.quote(title), timeout=7)
        wikitext = ((wt or {}).get("parse") or {}).get("wikitext", {}).get("*", "") \
            if isinstance(((wt or {}).get("parse") or {}).get("wikitext"), dict) else ""
        mm = re.search(r"\|\s*monnaie\s*=\s*([^\n]+)", wikitext, re.I)
        if mm:
            val = mm.group(1)
            val = re.sub(r"\[\[[^\]|]*\|([^\]]+)\]\]|\[\[([^\]]+)\]\]", r"\1\2", val)
            val = re.sub(r"<[^>]+>|\{\{[^{}]*\}\}", "", val)
            val = val.replace(_Q3, "").replace(_Q2, "").replace(_Q1, "").strip(" ;,.")
            val = re.sub(r"\s{2,}", " ", val)
            val = re.split(r"\.|Avant\s+\d|avant\s+\d|<br", val)[0].strip(" ;,.")
            if val and len(val) < 60 and "{" not in val:
                try:
                    import facts_engine
                    de = facts_engine._de(pays)
                except Exception:
                    de = "de " + pays
                return {"answer": f"La monnaie {de} est {val}.",
                        "source": f"Wikipédia — {title}", "url": url,
                        "score": 0.85, "title": title}
    except Exception:
        pass
    full = re.sub(r"(?m)^=+.*$", " ", full)
    for sentence in re.split(r"(?<=[.!?])\s+", full):
        low = normalize(sentence)
        if "monnaie" in low or "devise" in low:
            if any(d in low for d in DEVISES):
                sentence = re.sub(r"\s{2,}", " ", sentence).strip()
                if len(sentence) > 300:
                    sentence = sentence[:300].rsplit(" ", 1)[0] + "…"
                return {"answer": sentence, "source": f"Wikipédia — {title}",
                        "url": url, "score": 0.8, "title": title}
    for sentence in re.split(r"(?<=[.!?])\s+", full):
        low = normalize(sentence)
        if any(d in low for d in DEVISES) and re.search(
                r"national|officiel|circule|utilis|adopt|introduit|remplace", low):
            sentence = re.sub(r"\s{2,}", " ", sentence).strip()
            if 40 < len(sentence) <= 300:
                return {"answer": sentence, "source": f"Wikipédia — {title}",
                        "url": url, "score": 0.7, "title": title}
    return None


def _wiki_article(query, strict=True):
    """Article Wikipédia (texte complet) correspondant à une requête."""
    q = query.strip()
    if not q:
        return None
    s = _http_json(WIKI_API + "?action=query&list=search&format=json&srlimit=3&srsearch="
                   + urllib.parse.quote(q))
    hits = ((s or {}).get("query") or {}).get("search") or []
    q_toks = set(content_tokens(q))
    for hit in hits[:2]:
        title = hit["title"]
        t_toks = set(content_tokens(title))
        if strict and q_toks and t_toks and not (q_toks & t_toks) and len(q_toks) > 1:
            continue
        d = _http_json(WIKI_API + "?action=query&format=json&prop=extracts&explaintext=1"
                       "&redirects=1&titles=" + urllib.parse.quote(title))
        for p in ((d or {}).get("query") or {}).get("pages", {}).values():
            ex = (p.get("extract") or "").strip()
            if len(ex) < 80:
                continue
            return (p.get("title") or title, ex,
                    "https://fr.wikipedia.org/wiki/"
                    + urllib.parse.quote((p.get("title") or title).replace(" ", "_")))
    return None


# ---------------------------------------------------------------- 3. DDG instant

def _instant(query):
    url = ("https://api.duckduckgo.com/?q=" + urllib.parse.quote(query)
           + "&format=json&no_html=1&skip_disambig=1&kl=fr-fr")
    data = _http_json(url, timeout=7)
    if not data:
        return None
    abstract = (data.get("AbstractText") or "").strip()
    if len(abstract) < 40:
        return None
    return {"answer": _strip_html(abstract),
            "source": "DuckDuckGo Instant Answer",
            "url": data.get("AbstractURL") or "", "score": 0.7}


# ---------------------------------------------------------------- chaîne complète

_MISS = {}          # question → horodatage du dernier échec


def _recent_miss(question):
    t = _MISS.get(question)
    return t is not None and (time.time() - t) < 300


def lookup(question, budget=BUDGET):
    """Cherche une réponse en ligne, avec un budget de temps strict.
    Renvoie {answer, source, url, score} ou None."""
    question = (question or "").strip()
    if len(question) < 3:
        return None
    if _recent_miss(question):
        return None
    deadline = _deadline(budget)

    tr = _translation_answer(question)
    if tr:
        return tr

    # Sujet nettoyé de la tournure interrogative
    from knowledge_base import KnowledgeBase
    subject = KnowledgeBase._clean_query(question)
    if not content_tokens(subject):
        return None

    PERISHABLE = re.compile(r"\b(prix|cours|taux|score|r[ée]sultat|classement|m[ée]t[ée]o|"
                            r"aujourd'hui|aujourd hui|demain|cette semaine|en ce moment|"
                            r"actualit[ée]|combien\s+co[uû]te|quel\s+est\s+le\s+prix)\b", re.I)
    if PERISHABLE.search(question):
        try:
            found = web_search.web_answer(question)
        except Exception:
            found = None
        if found and found.get("reply"):
            return {"answer": found["answer"], "source": "DuckDuckGo + Jina Reader",
                    "url": found.get("url", ""), "score": 0.7}
        return None

    if MONNAIE_Q_RE.search(question) and not _out_of_time(deadline):
        mon = _monnaie_answer(question)
        if mon:
            return mon

    if TIME_Q_RE.match(question.strip()) and not _out_of_time(deadline):
        when = _when_answer(question)
        if when:
            return when

    for attempt in (subject, question):
        if _out_of_time(deadline):
            break
        w = _with_timeout(_wiki_summary, min(4.0, max(1.0, deadline - time.monotonic())), attempt)
        if w:
            return w

    if net_blocked():
        _MISS[question] = time.time()
        return None

    if not _out_of_time(deadline):
        i = _instant(subject)
        if i:
            return i

    if _out_of_time(deadline):
        print(f"[en-ligne] budget dépassé pour « {question[:40]} »")
        _MISS[question] = time.time()
        return None
    remaining = max(1.0, deadline - time.monotonic())
    found = _with_timeout(web_search.web_answer, min(remaining, 5.0), subject)
    if found and found.get("reply"):
        return {"answer": found["answer"], "source": "DuckDuckGo + Jina Reader",
                "url": found.get("url", ""), "score": found.get("score", 0.6)}
    _MISS[question] = time.time()
    return None


if __name__ == "__main__":
    import sys
    for q in (sys.argv[1:] or ["comment dit-on merci en anglais",
                               "qui a inventé le téléphone",
                               "qu'est-ce que le cacao",
                               "capitale de la Tanzanie"]):
        r = lookup(q)
        print(f"— {q}\n  {r}\n")

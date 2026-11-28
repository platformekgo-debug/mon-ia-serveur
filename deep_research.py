# -*- coding: utf-8 -*-
"""
Recherche multi-étapes (Deep Research).

Au lieu d'une seule requête, l'IA travaille comme un enquêteur :

  1. décompose la question (sous-questions + mots-clés) ;
  2. lance une recherche DuckDuckGo ;
  3. lit les meilleures pages (Jina Reader) et en extrait les passages utiles ;
  4. vérifie ce qu'elle a : assez d'éléments ? assez de sources ?
     Un détail manque-t-il (« quel montant ? », « quelle date ? ») ?
  5. si oui, formule une requête plus précise et recommence ;
  6. seulement quand elle a toutes les pièces, elle rédige la réponse.

Elle possède un budget de temps (aucune attente sans fin) et raconte
chaque étape pour que l'utilisateur voie le raisonnement.
"""

import concurrent.futures as futures
import re
import threading
import time
import urllib.parse

import web_search
from knowledge_base import content_tokens

_WIKI_PAUSE = 0.0           # horodatage : silence imposé par Wikipédia (429)
MAX_ROUNDS = 3              # nombre de recherches successives
MAX_PAGES = 4               # pages lues à chaque tour
PAGE_TIMEOUT = 7.0          # secondes par page
PAGE_WORKERS = 4            # pages lues en même temps
MAX_SECONDS = 25.0          # budget total
MIN_CONFIDENT_SCORE = 0.55  # en dessous, on considère qu'il manque des pièces

# Ce qu'une réponse doit contenir pour être considérée comme complète
EXPECTED = {
    "quantite": re.compile(r"\d", re.I),
    "date": re.compile(r"\b(?:1[89]\d\d|20\d\d)\b|\b(?:janvier|f[ée]vrier|mars|avril|mai|"
                       r"juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre)\b", re.I),
    "nom": re.compile(r"\b[A-ZÀ-Ý][a-zà-ÿ]{2,}"),
}

STOP = set("""le la les un une des du de d' et ou mais donc car que qui quoi dont ou
quel quelle quels quelles est sont etait etaient a ai as ont avons avez pour dans
sur avec sans sous entre par plus moins tres bien tout tous toute toutes cela ceci
combien comment pourquoi quand quel est-ce qu'est ce que qu'un qu'une y il elle on
nous vous je tu me te se sa son ses leur leurs mon ma mes ton ta tes au aux en
the of and to in for is are was were how what why when which who whom this that""".split())

RELAUNCH_TEMPLATES = [
    "{base} chiffres officiels {annee}",
    "{base} montant exact FCFA aujourd'hui",
    "{base} prix actuel par kilogramme",
    "{base} selon {source}",
    "{base} détails précis montant date",
    "{base} explication complète",
]


# ---------------------------------------------------------------------------
# Décomposition de la question
# ---------------------------------------------------------------------------
def keywords(question):
    """Mots porteurs de sens, dans l'ordre, sans les mots vides."""
    toks = [t for t in content_tokens(question) if t not in STOP and len(t) > 2]
    # on garde les noms propres et les mots techniques
    seen, out = set(), []
    for t in toks:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def split_query(question):
    """
    « Quel est le prix du cacao en Côte d'Ivoire et qui le fixe ? »
    → ["le prix du cacao en Côte d'Ivoire", "qui fixe le prix du cacao"]
    """
    q = (question or "").strip().rstrip("?.! ")
    parts = re.split(r"\s+(?:et|puis|ainsi que|et aussi)\s+", q, flags=re.I)
    if len(parts) == 1:
        # « compare X et Y », « X ou Y » restent d'une seule pièce
        return [q]
    base = keywords(parts[0])
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(content_tokens(p)) <= 2 and base:
            # « et qui le fixe ? » → on rattache au sujet principal
            p = " ".join(base[:3]) + " " + p
        out.append(p)
    return out[:3]


CURRENCY_RE = re.compile(r"\b(?:FCFA|CFA|F\s?CFA|€|euros?|\$|USD|dollars?|francs?)\b|"
                         r"\d[\s\u00a0]?(?:FCFA|CFA|kg|kilo)", re.I)


def _needs(question):
    """Quels types d'information cette question exige-t-elle ?"""
    q = question.lower()
    needs = set()
    if re.search(r"\b(?:prix|cours|co[ûu]te|co[ûu]t|tarif|cotation|combien vaut)\b", q):
        needs.add("prix")
    if re.search(r"\b(?:population|habitants|superficie|nombre d'?\w+|combien de)\b", q):
        needs.add("quantite")
    if re.search(r"\b(?:combien|quel(?:le)? (?:est|fut|était) le (?:prix|montant|nombre|taux|"
                 r"chiffre)|nombre de|quantit|combien de)\b", q):
        needs.add("quantite")
    if re.search(r"\b(?:quand|quelle ann[ée]e|en quelle ann[ée]e|date|depuis quand|[àa] quelle "
                 r"[ée]poque)\b", q):
        needs.add("date")
    if re.search(r"\b(?:qui|quel(?:le)? (?:personne|homme|femme|savant|inventeur|pr[ée]sident))\b", q):
        needs.add("nom")
    return needs


# ---------------------------------------------------------------------------
# Lecture et extraction
# ---------------------------------------------------------------------------
def _sentences(text):
    text = re.sub(r"\s+", " ", text or "")
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 40]


JUNK_RE = re.compile(
    r"advertisement|discover more|invest in stocks|##|\*\*|\[\]\(|cookie|newsletter|"
    r"abonnez|s'abonner|se connecter|inscrivez|tous droits|mentions l[ée]gales|"
    r"politique de confidentialit|partager sur|t[ée]l[ée]charger l'appli|"
    r"javascript|enable js|votre navigateur|publicit[ée]|sponsoris[ée]|"
    r"lire aussi|voir aussi|sur le m[êe]me sujet|sommaire|menu principal|"
    r"font color|font opacity|text shadow|random \w+ generator|zip code|"
    r"settings off|calendrier nouvelles|nouvelles march[ée]s|"
    r"pr[ée]visions commodities|indicators pays|cookies? policy|"
    r"recevez nos|abonnez[- ]vous|share this|read more|lire la suite", re.I)


def _clean(sentence):
    """Enlève les résidus markdown et le bruit des sites."""
    s = re.sub(r"[*_#`]+", "", sentence or "")
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"\s+", " ", s).strip(" ·•-–—|")
    return s


def _is_junk(sentence):
    if JUNK_RE.search(sentence):
        return True
    letters = sum(c.isalpha() for c in sentence)
    if letters < 0.55 * max(1, len(sentence)):
        return True
    # collages de menus : « CalendrierNouvelles MarchésIndicators »…
    collages = re.findall(r"\b[A-ZÀ-Ý][a-zà-ÿ]+[A-ZÀ-Ý]", sentence)
    if len(collages) >= 3:
        return True
    # suites de mots capitalisés sans verbes : menus, listes de villes/langues
    words = re.findall(r"[A-Za-zÀ-ÿ']+", sentence)
    if words:
        caps = sum(1 for w in words if w[:1].isupper())
        if caps / len(words) > 0.55 and len(words) > 6:
            return True
    return False


def _norm_spaces(x):
    return re.sub(r"\s+", " ", x or "").strip()


def _best_passages(text, terms, max_n=3, max_len=260):
    """Phrases qui contiennent le plus de mots-clés de la question."""
    best = []
    for raw in _sentences(text)[:150]:
        s = _clean(raw)
        if len(s) < 45 or _is_junk(s):
            continue
        low = s.lower()
        hits = sum(1 for t in terms if t in low)
        if hits:
            best.append((hits, s))
    best.sort(key=lambda x: -x[0])
    out = []
    for _, s in best[:max_n]:
        out.append(s if len(s) <= max_len else s[:max_len].rsplit(" ", 1)[0] + "…")
    return out


QUANTITY_RE = re.compile(
    r"\b\d{1,3}(?:[ \u00a0.,]\d{3})+\b|"                       # 1 200 / 363,626
    r"\d+(?:[.,]\d+)?\s*(?:FCFA|CFA|F\s?CFA|€|euros?|\$|USD|dollars?|%|"
    r"kg|kilos?|tonnes?|litres?|habitants?|millions?|milliards?| francs?)\b|"
    r"\b(?:prix|cours|co[ûu]t|tarif|taux|population)\b[^.\n]{0,40}?\d", re.I)


def _has_number(passages):
    """Un vrai chiffre utile (montant, quantité), pas une simple année."""
    return any(QUANTITY_RE.search(p) for p in passages)


def _score_passage(p, terms, needs):
    """Classe les passages : un chiffre quand la question en exige un."""
    low = p.lower()
    score = 0.0
    if needs and CURRENCY_RE.search(p):
        score += 5.0            # question de prix : une somme en devise d'abord
    if needs and re.search(r"\b(?:kg|kilo|kilogramme|tonne|litre|sac)\b", low):
        score += 1.5            # un prix au kilo vaut mieux qu'un indice
    if QUANTITY_RE.search(p):
        score += 3.0 if needs else 0.5
    if re.search(r"\d", p):
        score += 0.5
    hits = sum(1 for t in terms if t in low)
    score += 1.5 * (hits / max(1, len(terms)))
    # une phrase complète se termine par un point et contient un verbe courant
    if re.search(r"\b(?:est|sont|était|atteint|s'élève|coûte|vaut|représente|compte)\b", low):
        score += 0.8
    if 60 <= len(p) <= 300:
        score += 0.3
    return score


def _wiki_fallback(question, terms=None, needs=None):
    """
    Secours quand DuckDuckGo refuse : recherche Wikipédia par mots-clés,
    puis on choisit la phrase qui contient le chiffre demandé.
    """
    import json as _json
    import urllib.parse as _up
    import urllib.request as _ur
    if _WIKI_PAUSE > time.time():
        return None          # Wikipédia nous a limités récemment : on attend

    UA = {"User-Agent": "MonIA/3.0 (assistant personnel; usage local; fr)",
          "Accept-Language": "fr"}
    needs = needs if needs is not None else _needs(question)
    terms = terms or keywords(question)

    def _get(url):
        global _WIKI_PAUSE
        time.sleep(0.6)      # politesse : jamais deux requêtes d'affilée
        req = _ur.Request(url, headers=UA)
        try:
            with _ur.urlopen(req, timeout=10) as r:
                return _json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            if getattr(e, "code", None) == 429:
                _WIKI_PAUSE = time.time() + 120     # 2 minutes de silence
            raise

    # 1) recherche par mots-clés (plus souple qu'un titre exact)
    requete = " ".join(sorted(terms, key=lambda t: -len(t))[:4]) or question
    try:
        d = _get("https://fr.wikipedia.org/w/api.php?action=query&list=search&format=json"
                 "&srlimit=3&srsearch=" + _up.quote(requete))
        titres = [x["title"] for x in (d.get("query", {}).get("search") or [])]
    except Exception:
        titres = []

    # 2) lecture des 2 premiers articles, on garde la meilleure phrase
    meilleur = None
    for titre in titres[:2]:
        try:
            d = _get("https://fr.wikipedia.org/w/api.php?action=query&format=json"
                     "&prop=extracts&explaintext=1&exchars=1200&titles=" + _up.quote(titre))
            pages = (d.get("query") or {}).get("pages") or {}
            extrait = next((p.get("extract") or "" for p in pages.values()), "")
        except Exception:
            continue
        if not extrait:
            continue
        phrases = [p.strip() for p in re.split(r"(?<=[.!?])\s+", extrait)
                   if 40 <= len(p.strip()) <= 320 and not _is_junk(p)]
        # score : chiffre attendu + recouvrement des mots-clés
        def _sc(ph):
            v = 0.0
            if any(t in ph.lower() for t in terms):
                v += 2.0
            if "quantite" in needs or "prix" in needs:
                if QUANTITY_RE.search(ph):
                    v += 3.0
                if CURRENCY_RE.search(ph):
                    v += 2.0
            if re.search(r"\b(?:population|habitants|prix|superficie|production|"
                         r"compte|s'[ée]l[èe]ve|atteint)\b", ph, re.I):
                v += 1.5
            return v
        phrases.sort(key=_sc, reverse=True)
        if phrases and (meilleur is None or _sc(phrases[0]) > meilleur[0]):
            meilleur = (_sc(phrases[0]), titre, phrases[0])

    if not meilleur or meilleur[0] < 2.0:
        return None
    # le passage doit vraiment parler du sujet (pas de l'esclavage pour un prix)
    low = meilleur[2].lower()
    if not any(t in low for t in terms):
        return None
    # question de prix : sans devise, on ne fait pas passer ça pour un prix
    if "prix" in needs and not CURRENCY_RE.search(meilleur[2]):
        return None
    _, titre, phrase = meilleur
    return {
        "answer": phrase,
        "title": titre,
        "url": "https://fr.wikipedia.org/wiki/" + _up.quote(titre.replace(" ", "_")),
        "source": "Wikipédia",
        "score": 0.75,
    }


# ---------------------------------------------------------------------------
# Boucle principale
# ---------------------------------------------------------------------------
def research(question, max_rounds=MAX_ROUNDS, max_seconds=MAX_SECONDS, on_step=None):
    """
    Renvoie dict(answer, steps, sources, score, rounds, elapsed).
    on_step(texte) est appelé à chaque étape (pour l'affichage).
    """
    t0 = time.time()
    question = (question or "").strip()
    if not question:
        return {"answer": None, "steps": [], "sources": [], "score": 0.0,
                "rounds": 0, "elapsed": 0.0}

    steps, sources, passages = [], [], []
    terms = keywords(question)
    needs = _needs(question)
    tried_queries = set()
    queries = split_query(question)
    used_pages = set()
    rounds = 0
    confidence = 0.0
    answer = None

    def note(txt):
        steps.append(txt)
        if on_step:
            try:
                on_step(txt)
            except Exception:
                pass

    while rounds < max_rounds and (time.time() - t0) < max_seconds:
        rounds += 1
        query = queries[0] if queries else question
        if query.lower() in tried_queries:
            query = f"{query} " + " ".join(terms[:2])
        tried_queries.add(query.lower())

        note(f"Recherche {rounds} : « {query} »")
        try:
            results = web_search.search(query, max_results=5)
        except Exception:
            results = []

        if not results:
            note("DuckDuckGo n'a rien renvoyé (ou est momentanément en pause).")
            # Secours : Wikipédia par mots-clés (le chiffre y est souvent :
            # population, superficie, production, dates)
            w = _wiki_fallback(question, terms, needs)
            if False:
                pass
            if w and w.get("answer"):
                note("DuckDuckGo bloqué → secours Wikipédia : « "
                     + str(w.get("title") or question) + " »")
                return {"answer": w["answer"], "steps": steps,
                        "sources": [{"title": w.get("title") or question,
                                     "url": w.get("url") or ""}],
                        "score": w.get("score", 0.6), "rounds": rounds,
                        "has_quantity": bool(QUANTITY_RE.search(w["answer"])),
                        "needed_quantity": "quantite" in needs,
                        "elapsed": round(time.time() - t0, 2),
                        "fallback": "wikipedia"}
            # on tente une reformulation plus large
            queries = [f"{' '.join(terms[:4])}"] if terms else queries[1:]
            if not queries:
                break
            continue

        # Lecture des meilleures pages EN PARALLÈLE (4 à la fois)
        todo = []
        for r in results:
            url = r.get("url") or ""
            if not url or url in used_pages:
                continue
            used_pages.add(url)
            todo.append(r)
            if len(todo) >= MAX_PAGES:
                break

        def _read(item):
            try:
                return item, web_search.read_page(item.get("url") or "", timeout=PAGE_TIMEOUT)
            except Exception:
                return item, ""

        read = 0
        if todo:
            with futures.ThreadPoolExecutor(max_workers=PAGE_WORKERS) as pool:
                for r, md in pool.map(_read, todo):
                    if (time.time() - t0) > max_seconds:
                        continue
                    read += 1
                    snippet = _clean(r.get("snippet") or "")
                    page_passages = []
                    if len(snippet) >= 45 and not _is_junk(snippet):
                        page_passages.append(snippet)
                    if md:
                        page_passages += _best_passages(md, terms, max_n=3)
                    if page_passages:
                        passages.extend(page_passages)
                        sources.append({"title": r.get("title") or r.get("url"),
                                        "url": r.get("url"), "passages": page_passages[:3]})

        note(f"{read} page(s) lue(s), {len(passages)} passage(s) utile(s) retenu(s).")

        # --- Bilan : a-t-on toutes les pièces ? ---
        joined = " ".join(passages).lower()
        hits = sum(1 for t in terms if t in joined)
        ratio = hits / max(1, len(terms))
        missing = []
        if "quantite" in needs and not _has_number(passages):
            missing.append("un chiffre ou un montant précis")
        if "prix" in needs and not any(CURRENCY_RE.search(x) for x in passages):
            missing.append("un prix avec sa devise")
        if "date" in needs and not EXPECTED["date"].search(" ".join(passages)):
            missing.append("une date")
        if "nom" in needs and not EXPECTED["nom"].search(" ".join(passages)):
            missing.append("un nom de personne")
        if len(sources) < 2:
            missing.append("une deuxième source")

        confidence = round(min(1.0, 0.55 * ratio + 0.15 * min(len(sources), 3) +
                               (0.15 if _has_number(passages) else 0.0)), 3)

        if ratio >= 0.5 and not missing and len(passages) >= 2:
            note("J'ai les pièces principales : je peux répondre.")
            break

        if missing:
            note("Il me manque " + ", ".join(missing[:2]) + " → je précise la recherche.")

        # --- Reformulation ciblée pour le tour suivant ---
        base = " ".join(sorted(terms, key=lambda t: -len(t))[:4]) or question
        if "prix" in needs:
            base = base + " prix FCFA kilogramme"
        year = time.strftime("%Y")
        existing = {q.lower() for q in queries}
        for tpl in RELAUNCH_TEMPLATES:
            cand = tpl.format(base=base, annee=year, source="sources officielles")
            if cand.lower() not in tried_queries and cand.lower() not in existing:
                queries = [cand]
                break
        else:
            # plus rien à essayer : on s'arrête avec ce qu'on a
            break

    if not passages:
        return {"answer": None, "steps": steps, "sources": sources, "score": 0.0,
                "rounds": rounds, "elapsed": round(time.time() - t0, 2),
                "missing": True}

    answer = _compose(question, passages, sources, steps, needs=needs)
    if answer is None:
        return {"answer": None, "steps": steps, "sources": sources, "score": 0.0,
                "rounds": rounds, "elapsed": round(time.time() - t0, 2), "missing": True}
    return {"answer": answer, "steps": steps, "sources": sources,
            "passages": passages[:8],
            "score": round(confidence, 3), "rounds": rounds,
            "has_quantity": _has_number(passages),
            "needed_quantity": "quantite" in needs,
            "elapsed": round(time.time() - t0, 2)}


def _compose(question, passages, sources, steps, needs=None):
    """Rédige une réponse : le passage qui contient le chiffre attendu d'abord."""
    # On dédoublonne les passages proches
    uniq = []
    for p in passages:
        sig = _norm_spaces(p)[:60].lower()
        if not any(sig == _norm_spaces(q)[:60].lower() for q in uniq):
            uniq.append(p)
    terms = keywords(question)
    needs = needs if needs is not None else _needs(question)
    prio = bool(needs & {"quantite", "prix"})

    def _pertinent(p):
        low = p.lower()
        return any(t in low for t in terms)

    # d'abord les passages qui parlent vraiment du sujet, puis les autres
    uniq.sort(key=lambda p: (0 if _pertinent(p) else 1, -_score_passage(p, terms, prio)))
    if uniq and not _pertinent(uniq[0]):
        # aucun passage ne parle du sujet : on ne fait pas semblant de répondre
        return None
    main = _clean(uniq[0])
    extra = [_clean(p) for p in uniq[1:3] if _clean(p).lower() != main.lower()]
    extra = [e for e in extra if len(e) > 45 and not _is_junk(e)]

    body = main.rstrip()
    if not body.endswith((".", "!", "?", "…")):
        body += "."
    out = body
    if extra:
        out += "\n\n" + "\n".join("• " + e for e in extra)
    return out


# ---------------------------------------------------------------------------
# Exécution avec suivi en direct (pour /api/research)
# ---------------------------------------------------------------------------
class Job:
    """Recherche lancée en arrière-plan, dont on peut suivre les étapes."""

    def __init__(self, question):
        self.question = question
        self.steps = []
        self.done = False
        self.result = None
        self.started = time.time()
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def _run(self):
        try:
            self.result = research(self.question, on_step=self._push)
        except Exception as e:                                   # pragma: no cover
            self.result = {"answer": None, "steps": self.steps, "sources": [],
                           "score": 0.0, "error": f"{type(e).__name__}: {e}"}
        finally:
            self.done = True

    def _push(self, txt):
        with self._lock:
            self.steps.append({"t": round(time.time() - self.started, 2), "text": txt})

    def snapshot(self):
        with self._lock:
            steps = list(self.steps)
        return {"question": self.question, "done": self.done, "steps": steps,
                "elapsed": round(time.time() - self.started, 2),
                "result": self.result}


JOBS = {}


def start_job(question, key=None):
    job = Job(question).start()
    JOBS[key or question[:80]] = job
    # ménage : on ne garde que les 20 dernières
    if len(JOBS) > 20:
        for k in list(JOBS)[:-20]:
            JOBS.pop(k, None)
    return job


def get_job(key):
    return JOBS.get(key) or JOBS.get(key[:80])


def looks_like_deep_research(message):
    m = (message or "").lower()
    return bool(re.search(r"\b(?:recherche (?:approfondie|multi|en plusieurs [ée]tapes|compl[eè]te)|"
                          r"deep research|enqu[eê]te|fais des recherches|"
                          r"cherche et v[ée]rifie|creuse (?:le sujet|la question))\b", m))

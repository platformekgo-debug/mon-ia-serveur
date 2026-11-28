# -*- coding: utf-8 -*-
"""
Base de données INFINIE de l'IA — deux sources :
  1. Mémoire locale SQLite + FTS5 : stockage ILLIMITÉ de faits, recherche plein texte
  2. Wikipédia (fr) : accès aux connaissances humaines via l'API MediaWiki
"""

import datetime
import json
import os
import re
import sqlite3
import unicodedata
import time
import urllib.error
import urllib.parse
import urllib.request

WIKI_API = "https://fr.wikipedia.org/w/api.php"
# Politique Wikimedia : nom/version + contact, sinon HTTP 429 (trop de requêtes)
USER_AGENT = ("MonIA-Assistant/1.1 (https://github.com/mon-ia; contact@mon-ia.local) "
              "Python-urllib/3")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9\s]", " ", text)


def tokens(text: str):
    return normalize(text).split()


# Mots-outils exclus des recherches : sinon « est » matche tout !
SEARCH_STOP = set("""
le la les de des du un une et en est sont etre a au aux que qui quoi dont pour
par sur sous dans avec sans ce cet cette ces je tu il elle on nous vous ils
elles me te se lui leur d l s c n j m qu pas plus très tout tous toute toutes
comme mais donc or ni car si oui non ou où quand comment quel quelle quels
quelles combien pourquoi cest nest toi vous mon ma mes ton ta tes leur nos vos
cest quoi quel est quelle est qui est
""".split())


def content_tokens(text: str):
    """Mots significatifs (sans mots-outils) pour une recherche pertinente."""
    return [t for t in tokens(text) if len(t) >= 3 and t not in SEARCH_STOP]


class KnowledgeBase:
    """Stockage infini (SQLite) + recherche externe (Wikipédia)."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._init_db()

    # ---------- connexion ----------
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=15000")
        except sqlite3.DatabaseError:
            pass
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'apprentissage',
                created_at TEXT NOT NULL
            )""")
            conn.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
                question, answer, tokenize='unicode61'
            )""")
            # Table FTS5 classique (contenu interne) → DELETE standard,
            # pas la commande 'delete' réservée aux tables à contenu externe.
            conn.execute("DROP TRIGGER IF EXISTS facts_ai")
            conn.execute("DROP TRIGGER IF EXISTS facts_ad")
            conn.execute("DROP TRIGGER IF EXISTS facts_au")
            conn.execute("""CREATE TRIGGER facts_ai AFTER INSERT ON facts BEGIN
                INSERT INTO facts_fts(rowid, question, answer)
                VALUES (new.id, new.question, new.answer);
            END""")
            conn.execute("""CREATE TRIGGER facts_ad AFTER DELETE ON facts BEGIN
                DELETE FROM facts_fts WHERE rowid = old.id;
            END""")
            conn.execute("""CREATE TRIGGER facts_au AFTER UPDATE ON facts BEGIN
                DELETE FROM facts_fts WHERE rowid = old.id;
                INSERT INTO facts_fts(rowid, question, answer)
                VALUES (new.id, new.question, new.answer);
            END""")

    # ---------- écriture ----------
    def add_fact(self, question: str, answer: str, source: str = "apprentissage") -> bool:
        question = (question or "").strip()
        answer = (answer or "").strip()
        if not question or not answer:
            return False
        with self._connect() as conn:
            dup = conn.execute(
                "SELECT id FROM facts WHERE question = ? AND answer = ?",
                (question, answer),
            ).fetchone()
            if dup:
                return False
            conn.execute(
                "INSERT INTO facts (question, answer, source, created_at) VALUES (?,?,?,?)",
                (question, answer, source,
                 datetime.datetime.now().isoformat(timespec="seconds")),
            )
        return True

    def delete(self, fact_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
            return cur.rowcount > 0

    # ---------- lecture ----------
    def count(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM facts").fetchone()[0]

    def count_by_source(self, source: str) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM facts WHERE source = ?",
                               (source,)).fetchone()
            return row[0] if row else 0

    def recent(self, limit: int = 50):
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, question, answer, source, created_at "
                "FROM facts ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def search(self, query: str, limit: int = 3, min_ratio: float = 0.34):
        """Recherche plein texte (FTS5/BM25) — uniquement sur mots significatifs."""
        toks = content_tokens(query)
        if not toks:
            return []
        match = " OR ".join(f'"{t}"' for t in toks[:12])
        with self._connect() as conn:
            try:
                rows = conn.execute(
                    """SELECT f.id, f.question, f.answer, f.source, f.created_at,
                              bm25(facts_fts) AS score
                       FROM facts_fts JOIN facts f ON f.id = facts_fts.rowid
                       WHERE facts_fts MATCH ?
                       ORDER BY score LIMIT ?""",
                    (match, limit * 3),
                ).fetchall()
            except sqlite3.OperationalError:
                return []
        # Filtrage de pertinence : exiger un recouvrement réel
        results = []
        for r in rows:
            r = dict(r)
            hay = set(content_tokens(r["question"] + " " + r["answer"]))
            overlap = len(hay & set(toks))
            if overlap >= 1 and overlap / len(toks) >= min_ratio:
                results.append(r)
            if len(results) >= limit:
                break
        return results

    # ---------- Wikipédia : connaissances infinies ----------
    @staticmethod
    def _http_json(url: str, timeout: float = 6.0):
        for attempt in range(2):
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:  # trop de requêtes → courte pause
                    time.sleep(min(float(e.headers.get("Retry-After") or 1), 2.0))
                    continue
                raise

    @staticmethod
    def _clean_query(query: str) -> str:
        """Retire les tournures interrogatives pour ne garder que le sujet."""
        q = (query or "").strip().rstrip(" ?.!…")
        q = re.sub(
            r"^(?:(?:tu\s+sais|sais[-\s]tu|dis[-\s]moi|dites[-\s]moi)\s+)?"
            r"(?:c'?est\s+quoi|cest\s+quoi|qui\s+est|qui\s+sont|quel\s+est|"
            r"quelle\s+est|quels\s+sont|quelles\s+sont|définis|definis|"
            r"définition\s+de|definition\s+de|parle[-\s]?moi\s+de|"
            r"raconte[-\s]?moi\s+de|comment\s+(?:fonctionne|marche)|"
            r"quel\s+[âa]ge\s+(?:a|avait|aura|a\s+eu)(?:[-\s]t[-\s](?:il|elle))?|"
            r"o[uù]\s+se\s+trouve(?:nt)?|o[uù]\s+est\s+situ[ée]e?|o[uù]\s+est|o[uù]\s+sont|"
            r"quand\s+(?:est\s+n[ée]e?|est\s+mort|est\s+morte|a\s+[ée]t[ée]|a\s+eu\s+lieu|"
            r"est|a|sont|ont)|"
            r"qui\s+(?:a|ont)\s+(?:créé|cree|inventé|invente|fondé|fonde|écrit|ecrit|"
            r"découvert|decouvert|gagné|gagne|construit|réalisé|realise|chanté|chante|"
            r"composé|compose|peint|dirigé|dirige|remporté|remporte)|"
            r"en\s+quelle\s+ann[ée]e|combien\s+d'habitants\s+(?:a|à|compte|y\s+a[-\s]t[-\s]il\s+à)|"
            r"qu'?est[-\s]ce\s+que?|que\s+signifie|que\s+veut\s+dire|"
            r"explique(?:[-\s]moi)?|dis[-\s]moi\s+tout\s+sur|"
            r"pourquoi|combien|connais[-\s]?tu|savez[-\s]?vous)\s+",
            "", q, flags=re.I)
        q = re.sub(r"^(?:les|le|la|une|un|des|du|de)\s+|^[dl]['’]", "", q, count=1, flags=re.I)
        return q.strip(" ?.!…") or (query or "").strip()

    _wiki_cache = {}

    def wiki(self, query: str, limit: int = 600, topic: str = None):
        """Cherche un sujet sur Wikipédia (avec cache mémoire des réponses trouvées)."""
        key = (self._clean_query(topic or query).lower(), limit)
        if key in self._wiki_cache:
            return self._wiki_cache[key]
        res = self._wiki_fetch(query, limit, topic)
        if res:
            if len(self._wiki_cache) > 500:
                self._wiki_cache.clear()
            self._wiki_cache[key] = res
        return res

    def _wiki_fetch(self, query: str, limit: int = 600, topic: str = None):
        q = self._clean_query(topic or query)
        q_toks = content_tokens(q)
        if not q_toks:
            return None
        try:
            url = (WIKI_API + "?action=query&list=search&format=json&srlimit=3&srsearch="
                   + urllib.parse.quote(q))
            data = self._http_json(url)
            hits = data.get("query", {}).get("search", [])
            if not hits:
                return None
            title = hits[0]["title"]
            url2 = (WIKI_API + "?action=query&format=json&prop=extracts"
                    "&exintro=1&explaintext=1&redirects=1&titles="
                    + urllib.parse.quote(title))
            data2 = self._http_json(url2)
            extract = ""
            for page in data2.get("query", {}).get("pages", {}).values():
                extract = page.get("extract") or ""
                break
            extract = re.sub(r"\s+", " ", extract).strip()
            if not extract:
                return None
            full = extract[:5000]
            # Garde-fou : chevauchement réel (radical de 6 caractères)
            hay = set(content_tokens(title + " " + extract[:400]))
            hay_roots = {t[:6] for t in hay} | hay
            if not any(t in hay_roots or t[:6] in hay_roots for t in q_toks):
                return None
            if len(extract) > limit:
                cut = extract[:limit]
                stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
                extract = cut[:stop + 1] if stop > 200 else cut.rstrip() + "…"
            return {
                "title": title,
                "extract": extract,
                "full": full,
                "url": "https://fr.wikipedia.org/wiki/"
                        + urllib.parse.quote(title.replace(" ", "_")),
            }
        except Exception:
            return None

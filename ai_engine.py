# -*- coding: utf-8 -*-
"""
Cerveau de l'IA — Réseau de neurones (numpy) pour classification d'intentions.
Fonctionnalités : bag-of-words français, apprentissage en ligne, mémoire,
réponses dynamiques (heure/date/nom), persistance du modèle.
"""

import json
import os
import time
import re
import random
import unicodedata
import ast
import math
import datetime
from urllib.parse import quote_plus
import sqlite3
import numpy as np

from knowledge_base import KnowledgeBase, content_tokens, SEARCH_STOP
import web_search
import online_answers
import facts_engine
import code_writer
import deep_research
import llm_bridge
import python_sandbox

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODEL_DIR = os.path.join(BASE_DIR, "model")
INTENTS_FILE = os.path.join(DATA_DIR, "intents.json")
LEARNED_FILE = os.path.join(DATA_DIR, "learned.json")
MEMORY_FILE = os.path.join(DATA_DIR, "memory.json")
HISTORY_DB = os.path.join(DATA_DIR, "history.db")
WEIGHTS_FILE = os.path.join(MODEL_DIR, "weights.npz")
META_FILE = os.path.join(MODEL_DIR, "meta.json")

CONFIDENCE_THRESHOLD = 0.35
HIDDEN = 128

# On garde les mots-outils discriminants (qui, que, es, tu…) : en classification
# d'intentions, ils portent beaucoup d'information !
STOPWORDS = set(
    """le la les de des du un une et en a au aux d l s c j m n y
    dans sur sous avec pour par""".split()
)

JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin",
           "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().strip())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9\s']", " ", text)


def tokenize(text: str):
    tokens = []
    for w in normalize(text).split():
        if w in STOPWORDS or len(w) == 0:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        tokens.append(w)
    return tokens



# ---------- calculatrice (évaluation SÛRE, sans eval) ----------
CALC_PREFIX_RE = re.compile(
    r"^(?:(?:dis[-\s]moi\s+)?combien\s+(?:font|fait|ça\s+fait|ca\s+fait|égale?|egale?|vaut|donne)|"
    r"calcule[rz]?(?:[-\s]moi)?|calcul|résous|resous|(?:quel\s+est\s+le\s+)?r[ée]sultat\s+de|"
    r"que\s+(?:vaut|valent|font|fait)|(?:ça|ca)\s+fait\s+combien|combien)\s*[:=]?\s*", re.I)
CALC_SUFFIX_RE = re.compile(
    r"\s*(?:=\s*\??|=\s*combien|(?:ça|ca)\s+fait\s+combien|font\s+combien|fait\s+combien|"
    r"égal(?:e)?\s+(?:à\s+)?combien|egal(?:e)?\s+(?:a\s+)?combien|donne\s+combien|"
    r"c'est\s+combien)\s*$", re.I)
CALC_WORDS = [
    (r"(\d),(\d)", r"\1.\2"),
    (r"(?<=\d) (?=\d{3}\b)", ""),
    (r"racine\s+carr[ée]e\s+(?:de\s+)?", " sqrt "),
    (r"racine\s+(?:de\s+)?", " sqrt "),
    (r"(\d+(?:\.\d+)?)\s*(?:%|pour\s*cents?|pourcents?)\s*(?:de|du|des|d')\s*", r" \1/100* "),
    (r"au\s+carr[ée]", " **2 "),
    (r"au\s+cube", " **3 "),
    (r"puissance", " ** "),
    (r"\^", " ** "),
    (r"multipli[ée]e?s?\s+par", " * "),
    (r"\bfois\b", " * "),
    (r"(?<=[\d\s)])[×xX](?=\s*[\d(])", " * "),
    (r"divis[ée]e?s?\s+par", " / "),
    (r"\bsur\b", " / "),
    (r"[÷:]", " / "),
    (r"\bplus\b", " + "),
    (r"\bmoins\b", " - "),
    (r"\bmodulo\b|\bmod\b", " % "),
]


def _calc_eval(node, depth=0):
    if depth > 60:
        raise ValueError("trop complexe")
    if isinstance(node, ast.Expression):
        return _calc_eval(node.body, depth + 1)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _calc_eval(node.operand, depth + 1)
        return v if isinstance(node.op, ast.UAdd) else -v
    if isinstance(node, ast.BinOp):
        a = _calc_eval(node.left, depth + 1)
        b = _calc_eval(node.right, depth + 1)
        op = node.op
        if isinstance(op, ast.Add):
            return a + b
        if isinstance(op, ast.Sub):
            return a - b
        if isinstance(op, ast.Mult):
            return a * b
        if isinstance(op, ast.Div):
            return a / b
        if isinstance(op, ast.Mod):
            return a % b
        if isinstance(op, ast.Pow):
            if abs(b) > 200 or abs(a) > 1e9:
                raise ValueError("trop grand")
            return a ** b
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id == "sqrt" and len(node.args) == 1 and not node.keywords:
        v = _calc_eval(node.args[0], depth + 1)
        if v < 0:
            raise ValueError("racine négative")
        return math.sqrt(v)
    raise ValueError("expression non autorisée")


def _fmt_num(v):
    if isinstance(v, int):
        return f"{v:,}".replace(",", " ")
    if isinstance(v, complex) or math.isinf(v) or math.isnan(v):
        raise ValueError("résultat invalide")
    if abs(v) >= 1e15:
        return f"{v:.6g}".replace(".", ",")
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}".replace(",", " ")
    s = f"{v:.6f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def compute(message: str):
    """« combien font 12 x 7 » → ("12 x 7", "84") ; None si ce n'est pas un calcul."""
    raw = (message or "").strip().rstrip("?!. ")
    expr = CALC_PREFIX_RE.sub("", raw, count=1)
    expr = CALC_SUFFIX_RE.sub("", expr).strip()
    if not re.search(r"\d", expr) or len(expr) > 120:
        return None
    # dates / téléphones : 12-03-2025, 07.08.09.10
    if re.fullmatch(r"\d+(?:\s*[-/.]\s*\d+){2,}", expr) or \
            re.fullmatch(r"(?:1[5-9]|20)\d\d\s*-\s*(?:1[5-9]|20)\d\d", expr):
        return None  # dates, téléphones, périodes (1939-1945)
    e = " " + expr.lower() + " "
    for pat, rep in CALC_WORDS:
        e = re.sub(pat, rep, e)
    e = re.sub(r"sqrt\s*(\d+(?:\.\d+)?)", r"sqrt(\1)", e)
    e = re.sub(r"sqrt\s*\(", "sqrt(", e)
    if not re.fullmatch(r"[\d\s.+\-*/%()]+", e.replace("sqrt", "")):
        return None
    try:
        tree = ast.parse(e.strip(), mode="eval")
    except SyntaxError:
        return None
    if not any(isinstance(nd, (ast.BinOp, ast.Call)) for nd in ast.walk(tree)):
        return None
    try:
        value = _fmt_num(_calc_eval(tree))
    except ZeroDivisionError:
        return (expr, "impossible (division par zéro) ➗🚫")
    except (ValueError, OverflowError, TypeError):
        return None
    return (expr, value)


class ChatAI:
    def __init__(self):
        self.intents = []
        self.vocab = []
        self.word2idx = {}
        self.W1 = self.b1 = self.W2 = self.b2 = None
        self.trained = False
        self.memory = self._load_json(MEMORY_FILE, {})
        # Base de données INFINIE : mémoire locale illimitée + Wikipédia
        self.kb = KnowledgeBase(os.path.join(DATA_DIR, "knowledge.db"))
        # Historique de conversation ILLIMITÉ (SQLite)
        self._init_history()
        self.load_knowledge()

    # ---------- historique de conversation illimité ----------
    def _init_history(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        conn = sqlite3.connect(HISTORY_DB, timeout=10)
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL,
                text TEXT NOT NULL,
                intent TEXT,
                created_at TEXT NOT NULL)""")
            conn.commit()
        finally:
            conn.close()

    def _add_history(self, role, text, intent=None):
        try:
            conn = sqlite3.connect(HISTORY_DB, timeout=10)
            conn.execute(
                "INSERT INTO history (role, text, intent, created_at) VALUES (?,?,?,?)",
                (role, (text or "")[:4000], intent,
                 datetime.datetime.now().isoformat(timespec="seconds")))
            conn.commit()
            conn.close()
        except Exception:
            pass

    # Les messages de la conversation EN COURS = ceux après le dernier marqueur 'reset'
    _SESSION_SQL = ("SELECT role, text, intent FROM history WHERE role IN ('user','bot') "
                    "AND id > (SELECT COALESCE(MAX(id), 0) FROM history WHERE role = 'reset') "
                    "ORDER BY id DESC LIMIT ?")

    def recent_history(self, n=10):
        """Derniers échanges [(role, text, intent), …] du plus ancien au plus récent."""
        try:
            conn = sqlite3.connect(HISTORY_DB, timeout=10)
            rows = conn.execute(self._SESSION_SQL, (n,)).fetchall()
            conn.close()
            return [(r[0], r[1], r[2]) for r in reversed(rows)]
        except Exception:
            return []

    def session_history(self, n=200):
        """Toute la conversation en cours (pour la réafficher après un rechargement)."""
        return self.recent_history(n)

    def history_count(self):
        """Nombre total de messages archivés (toutes conversations confondues)."""
        try:
            conn = sqlite3.connect(HISTORY_DB, timeout=10)
            n = conn.execute(
                "SELECT COUNT(*) FROM history WHERE role IN ('user','bot')").fetchone()[0]
            conn.close()
            return n
        except Exception:
            return 0

    def clear_history(self):
        """Nouvelle conversation : on pose un marqueur, l'archive reste intacte."""
        self._add_history("reset", "—")

    # ---------- persistance ----------
    @staticmethod
    def _load_json(path, default):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    @staticmethod
    def _save_json(path, obj):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)

    def load_knowledge(self):
        base = self._load_json(INTENTS_FILE, {"intents": []})
        learned = self._load_json(LEARNED_FILE, [])
        self.intents = list(base.get("intents", [])) + list(learned)

    def _fingerprint(self):
        return {
            "n_intents": len(self.intents),
            "n_patterns": sum(len(i["patterns"]) for i in self.intents),
        }

    def _build_vocab(self):
        words = set()
        for it in self.intents:
            for p in it["patterns"]:
                words.update(tokenize(p))
        self.vocab = sorted(words)
        self.word2idx = {w: i for i, w in enumerate(self.vocab)}

    # ---------- modèle ----------
    def bag(self, text: str) -> np.ndarray:
        vec = np.zeros(len(self.vocab))
        for w in tokenize(text):
            if w in self.word2idx:
                vec[self.word2idx[w]] = 1.0
        return vec

    def train(self, epochs=1500, lr=0.01):
        self._build_vocab()
        if not self.vocab or not self.intents:
            self.trained = False
            return

        X, y = [], []
        for idx, it in enumerate(self.intents):
            for p in it["patterns"]:
                X.append(self.bag(p))
                y.append(idx)
        X = np.array(X)
        y = np.array(y)
        n, h, m = len(self.vocab), HIDDEN, len(self.intents)
        Y = np.zeros((len(y), m))
        Y[np.arange(len(y)), y] = 1.0

        rng = np.random.default_rng(42)
        W1 = rng.normal(0, np.sqrt(2.0 / n), (n, h))
        b1 = np.zeros(h)
        W2 = rng.normal(0, np.sqrt(2.0 / h), (h, m))
        b2 = np.zeros(m)

        # Optimiseur Adam (converge bien plus vite que la descente simple quand
        # il y a beaucoup de contextes) + légère régularisation L2
        params = [W1, b1, W2, b2]
        m_ = [np.zeros_like(p) for p in params]
        v_ = [np.zeros_like(p) for p in params]
        beta1, beta2, eps, l2 = 0.9, 0.999, 1e-8, 1e-4
        # Entraînement avec arrêt anticipé si le réseau maîtrise bien les données
        for epoch in range(epochs):
            z1 = X @ W1 + b1
            a1 = np.maximum(0, z1)
            z2 = a1 @ W2 + b2
            z2c = z2 - z2.max(axis=1, keepdims=True)
            exp = np.exp(z2c)
            probs = exp / exp.sum(axis=1, keepdims=True)
            dz2 = (probs - Y) / len(X)
            dW2 = a1.T @ dz2 + l2 * W2
            db2 = dz2.sum(axis=0)
            dz1 = (dz2 @ W2.T) * (z1 > 0)
            dW1 = X.T @ dz1 + l2 * W1
            db1 = dz1.sum(axis=0)
            t = epoch + 1
            for i, g in enumerate((dW1, db1, dW2, db2)):
                m_[i] = beta1 * m_[i] + (1 - beta1) * g
                v_[i] = beta2 * v_[i] + (1 - beta2) * (g * g)
                mhat = m_[i] / (1 - beta1 ** t)
                vhat = v_[i] / (1 - beta2 ** t)
                params[i] -= lr * mhat / (np.sqrt(vhat) + eps)
            if epoch % 50 == 49:
                z1e = np.maximum(0, X @ W1 + b1)
                z2e = z1e @ W2 + b2
                pred = z2e.argmax(axis=1)
                if (pred == y).mean() >= 0.995 and epoch >= 300:
                    break

        self.W1, self.b1, self.W2, self.b2 = W1, b1, W2, b2
        self.trained = True

        acc = self._accuracy(X, y)
        os.makedirs(MODEL_DIR, exist_ok=True)
        np.savez(WEIGHTS_FILE, W1=W1, b1=b1, W2=W2, b2=b2)
        self._save_json(META_FILE, {**self._fingerprint(), "vocab": self.vocab,
                                    "accuracy": round(float(acc), 4)})
        with open(os.path.join(MODEL_DIR, "vocab.json"), "w", encoding="utf-8") as f:
            json.dump(self.vocab, f, ensure_ascii=False)
        return acc

    def _accuracy(self, X, y):
        z1 = np.maximum(0, X @ self.W1 + self.b1)
        z2 = z1 @ self.W2 + self.b2
        z2c = z2 - z2.max(axis=1, keepdims=True)
        pred = np.exp(z2c).argmax(axis=1)
        return (pred == y).mean()

    def load_weights(self):
        meta = self._load_json(META_FILE, None)
        if not meta or meta.get("n_patterns") != self._fingerprint()["n_patterns"] \
                or meta.get("n_intents") != self._fingerprint()["n_intents"]:
            return False
        try:
            data = np.load(WEIGHTS_FILE)
            self.W1, self.b1 = data["W1"], data["b1"]
            self.W2, self.b2 = data["W2"], data["b2"]
            self.vocab = meta.get("vocab") or self._load_json(
                os.path.join(MODEL_DIR, "vocab.json"), [])
            self.word2idx = {w: i for i, w in enumerate(self.vocab)}
            self.trained = True
            return True
        except Exception:
            return False

    def ensure_trained(self):
        if not self.load_weights():
            return self.train()
        return None

    # ---------- inférence ----------
    def predict(self, text: str):
        if not self.trained:
            return None, 0.0
        vec = self.bag(text)
        if vec.sum() == 0:  # aucun mot connu
            return None, 0.0
        z1 = np.maximum(0, vec @ self.W1 + self.b1)
        z2 = z1 @ self.W2 + self.b2
        z2c = z2 - z2.max()
        probs = np.exp(z2c)
        probs = probs / probs.sum()
        i = int(probs.argmax())
        return self.intents[i]["tag"], float(probs[i])

    # ---------- mémoire & dynamique ----------
    NAME_RE = re.compile(
        r"(?:je\s+m'appelle|mon\s+nom\s+est|appelle[-\s]?moi|mon\s+pseudo\s+est)\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\-' ]{0,28})",
        re.I,
    )

    # Mémoriser un fait : "retiens que Paris est la capitale de la France"
    FACT_RE = re.compile(
        r"^(?:retiens(?:[-\s]?toi)?|sache|mémorise|memorise|note(?:[-\s]?bien)?)\s+(?:que\s+|:)?\s*(.+)$",
        re.I,
    )

    # Question de connaissance : "c'est quoi X", "qui est X", "définition de X"…
    KNOWLEDGE_Q_RE = re.compile(
        r"^(?:c'?est\s+quoi|cest\s+quoi|qui\s+est|qui\s+sont|quel\s+est|quelle\s+est|"
        r"quels\s+sont|quelles\s+sont|définis|definis|définition\s+de|definition\s+de|"
        r"parle[-\s]?moi\s+de|raconte[-\s]?moi\s+de|connais[-\s]?tu|savez[-\s]?vous|"
        r"combien\s+y\s+a|pourquoi|comment\s+fonctionne|comment\s+marche|"
        r"o[uù]\s+se\s+trouve(?:nt)?|o[uù]\s+est\s+situ[ée]e?|o[uù]\s+sont|o[uù]\s+est|"
        r"c'?est\s+o[uù]|quand\s+(?:a|est|sont|était|etait|ont|aura|sera|commence|a\s+eu\s+lieu)|"
        r"qui\s+(?:a|ont)\s+(?:créé|cree|inventé|invente|fondé|fonde|écrit|ecrit|découvert|"
        r"decouvert|gagné|gagne|construit|réalisé|realise|chanté|chante|composé|compose|"
        r"peint|dirigé|dirige|remporté|remporte|tué|tue)|"
        r"en\s+quelle\s+ann[ée]e|combien\s+d'habitants|combien\s+de|qu'?est[-\s]ce\s+que?|"
        r"que\s+signifie|que\s+veut\s+dire|explique(?:[-\s]moi)?|dis[-\s]moi\s+tout\s+sur)\s+(.+)$",
        re.I,
    )

    # Formules polies devant une question : « tu sais où se trouve… », « dis-moi qui… »
    POLITE_PREFIX_RE = re.compile(
        r"^(?:(?:est[-\s]ce\s+que\s+)?(?:tu\s+(?:sais|peux\s+me\s+dire|pourrais\s+me\s+dire)|"
        r"sais[-\s]tu|peux[-\s]tu\s+me\s+dire|pourrais[-\s]tu\s+me\s+dire|vous\s+savez|"
        r"savez[-\s]vous|pouvez[-\s]vous\s+me\s+dire|pourriez[-\s]vous\s+me\s+dire)|"
        r"dis[-\s]moi|dites[-\s]moi|je\s+voudrais\s+savoir|j'aimerais\s+savoir|"
        r"je\s+veux\s+savoir)\s+(?:si\s+)?", re.I)
    # « tu connais Korhogo ? »
    KNOW_PREFIX_RE = re.compile(
        r"^(?:est[-\s]ce\s+que\s+)?(?:tu\s+connais|connais[-\s]tu|vous\s+connaissez|"
        r"connaissez[-\s]vous)\s+(.+?)\s*[?!.…]*$", re.I)
    # « comment faire le garba ? », « comment on dit merci en anglais ? » → le web
    HOWTO_RE = re.compile(
        r"^(?:comment\s+(?:faire|préparer|preparer|cuisiner|fabriquer|réussir|reussir|obtenir|"
        r"créer|creer|installer|apprendre|devenir|soigner|traiter|guérir|guerir|enlever|"
        r"nettoyer|réparer|reparer|écrire|ecrire|planter|cultiver|élever|elever|gagner|"
        r"économiser|economiser|perdre|prendre|dire|traduire|prononcer|on\s+dit|dit[-\s]on|"
        r"on\s+fait|fait[-\s]on|se\s+fait|se\s+dit|ça\s+se\s+dit|ca\s+se\s+dit)|"
        r"(?:la\s+)?recette\s+(?:de|du|des|d')|les\s+[ée]tapes\s+pour|traduis|traduire|"
        r"traduction\s+de)\b\s*(.*)$", re.I)
    # Question personnelle (« mon frère », « ma maison ») → mémoire uniquement
    FIRST_PERSON_RE = re.compile(r"\b(?:mon|ma|mes|je|me|moi)\b|\b[jm]'")

    # Recherche web forcée : "cherche sur le web X", "google X", "web: X"
    WEB_RE = re.compile(
        r"^\s*(?:🌐\s*)?(?:cherche(?:[-\s]?moi)?|trouve(?:[-\s]?moi)?|google|internet|"
        r"sur\s+le\s+web|web|recherche)\s*[:\-]?\s+(?:sur\s+(?:le\s+)?web\s*[:\-]?\s*)?(.+)$",
        re.I,
    )

    @staticmethod
    def _is_dynamic_question(text: str) -> bool:
        """Vrai pour les questions à réponse locale (heure, date…) — pas Wikipédia."""
        return bool(re.search(
            r"\b(quelle\s+heure|l'?heure|quel\s+jour|la\s+date|aujourd\s*['h]ui)\b",
            text, re.I))

    @staticmethod
    def _clean_md(text: str) -> str:
        """Nettoie le markdown des réponses web : [lien](url) → texte, **gras** → gras…"""
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
        text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
        text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", text)
        text = re.sub(r"`([^`]+)`", r"\1", text)
        text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)
        return text.strip()

    def _memory_lookup(self, query: str, sources=None):
        """
        Recherche STRICTE en base : au moins 60 % des mots significatifs de la
        requête doivent se trouver dans la QUESTION stockée. Évite qu'« Niger »
        ne matche un fait sur le « Sénégal » (un seul mot en commun).
        """
        q_toks = set(content_tokens(query))
        if not q_toks:
            return None
        for hit in self.kb.search(query, limit=5, min_ratio=0.2):
            if sources and hit["source"] not in sources:
                continue
            qhit = set(content_tokens(hit["question"]))
            if not qhit:
                continue
            coverage = len(q_toks & qhit) / len(q_toks)
            # Les nombres sont décisifs : « la CAN 2024 » ≠ « combien de fois la CAN »
            q_nums = set(re.findall(r"\d{3,4}", query))
            h_nums = set(re.findall(r"\d{3,4}", hit["question"]))
            if q_nums and not q_nums <= h_nums:
                continue
            if coverage >= 0.6:
                return hit
        return None

    def _save_memory(self):
        self._save_json(MEMORY_FILE, self.memory)

    def _fill(self, response: str) -> str:
        now = datetime.datetime.now()
        date_fr = f"{JOURS_FR[now.weekday()]} {now.day} {MOIS_FR[now.month - 1]} {now.year}"
        name = self.memory.get("name", "à vous")
        return (response
                .replace("{heure}", now.strftime("%H:%M"))
                .replace("{date}", date_fr)
                .replace("{utilisateur}", name))

    # ---------- conversation ----------
    # Intentions dont la réponse dépend du temps réel (jamais redirigées)
    DYNAMIC_TAGS = {"heure", "date", "meteo"}
    KNOWLEDGE_INTENTS = {"wikipedia", "web", "base_locale", "en_ligne", "date_evenement",
                         "traduction", "capitale", "monnaie", "continent", "ville_pays"}

    # Formes interrogatives (texte normalisé : minuscules, sans accents)
    QUESTION_RE = re.compile(
        r"^(?:qui|que|qu'|quoi|quel|quelle|quels|quelles|ou|quand|comment|combien|"
        r"pourquoi|est ce|en quelle|a quelle|dans quel|dans quelle|de quel|de quelle|"
        r"explique|dis moi|parle moi|raconte moi|donne moi|c'est quand|c'est ou|"
        r"c'est qui|c'est quoi|cest quoi|cest qui)\b")
    # La phrase s'adresse à l'IA (tu / ton / vous…) → pas une question de culture
    SECOND_PERSON_RE = re.compile(r"\b(?:tu|toi|te|ton|ta|tes|vous|votre|vos)\b|\bt'")
    # Pronoms qui renvoient au sujet précédent : « quel âge a-t-il ? »
    ANAPHORA_STRONG_RE = re.compile(
        r"\b(?:ce pays|cette ville|ce dernier|cette derniere|cet homme|cette femme|"
        r"cette personne|celui ci|celle ci|la bas|ce sujet|cette entreprise|ce groupe|"
        r"cette equipe|ce club|ce joueur|ce film|ce livre|cet artiste|ce chanteur|"
        r"cette chanteuse|ce president|cette region|ce continent|cet animal|ce plat|"
        r"cette langue|ce site|cette application|ce logiciel|cette maladie)\b")
    ANAPHORA_WEAK_RE = re.compile(
        r"\b(?:il|elle|ils|elles|lui|eux|son|sa|ses|leur|leurs|y)\b")
    NO_ANAPHORA_RE = re.compile(
        r"\b(?:heure|temps|meteo|pleut|pluie|neige|chaud|froid|soleil|il faut|faut il|"
        r"il y a|y a t il une?|il est temps|s'il te plait|s'il vous plait|stp|svp)\b")
    PRONOUNS = {"il", "elle", "ils", "elles", "lui", "eux", "son", "sa", "ses",
                "leur", "leurs", "y"}
    # Relances : « encore ! », « une autre »…
    MORE_RE = re.compile(
        r"^(?:encore|encore une?|encore une? autre|une? autre|une? de plus|continue|"
        r"vas y|va y|autre chose|et une? autre|raconte en une? autre|donne en une? autre|"
        r"redis|une? autre stp|une? autre svp|encore stp|encore svp|encore une? fois|"
        r"again|une? autre alors|encore encore)$")
    # Contextes « sociaux » : « encore » n'a pas de sens après eux
    SOCIAL_TAGS = {"salutations", "au_revoir", "merci", "comment_ca_va", "et_toi", "accord",
                   "refus", "excuses", "je_vais_bien", "salut_ivoirien", "identite", "age",
                   "humain", "heure", "date", "meteo", "createur", "critique", "amitie",
                   "nom_utilisateur", "memoire", "memoire_nom", "apprentissage", "base",
                   "recap", "web_aide", "web_vide", "inconnu", "fetes", "anniversaire",
                   "meteo_direct", "calcul_resultat", "contexte"}
    # Enchaîner un calcul : « plus 4 », « et fois 2 ? », « divisé par 3 »
    CALC_CHAIN_RE = re.compile(
        r"^(?:et\s+)?(?:si\s+(?:on|j'|je)\s*)?(?:(?:ajoute|rajoute|additionne)s?\s+|"
        r"(?:enleve|retire|soustrai[st]?|ote)s?\s+|(?=plus\b|moins\b|fois\b|multipli|divis|"
        r"au carre|au cube|puissance|[+\-*/x×÷^%]))(.+)$", re.I)
    DETAIL_RE = re.compile(
        r"^(?:et )?(?:pourquoi|comment ca|comment|c'est a dire|cad|explique|explique moi|"
        r"explique toi|developpe|precise|plus de details|plus de detail|des details|"
        r"dis m'en plus|dis moi en plus|dites m'en plus|j'en veux plus|en savoir plus|"
        r"la suite|et la suite|et apres|apres|continue l'explication|raconte plus|"
        r"donne plus de details|tu peux developper|tu peux preciser|tu peux expliquer|"
        r"encore des details|parle m'en plus|parle moi en plus|vraiment|ah bon|c'est vrai|"
        r"serieux|serieusement|interessant|et alors)$")
    # « et toi ? » juste après un sujet → l'avis de l'IA sur ce sujet
    ET_TOI_RE = re.compile(
        r"^(?:et )?(?:toi|vous)(?: alors| aussi| meme)?$|"
        r"^et (?:toi|vous) (?:tu aimes quoi|tu en penses quoi|vous en pensez quoi|"
        r"tu preferes quoi|vous preferez quoi)$")
    # Ellipse : « et le Mali ? » après « quelle est la capitale du Niger ? »
    ELLIPSIS_RE = re.compile(
        r"^et\s+(?:pour\s+|avec\s+|en\s+|au\s+|aux\s+|à\s+|a\s+|chez\s+)?"
        r"(?:le\s+|la\s+|les\s+|l'|du\s+|de\s+la\s+|des\s+|de\s+l'|de\s+|d')?"
        r"(.+?)\s*[?!.…]*$", re.I)
    ELLIPSIS_STOP = {"toi", "vous", "moi", "nous", "lui", "elle", "eux", "elles", "ca",
                     "cela", "ceci", "puis", "apres", "alors", "ensuite", "sinon", "donc",
                     "voila", "maintenant", "encore", "aussi", "demain", "hier", "si",
                     "aujourd'hui", "ce", "comment", "pourquoi", "quoi", "quand", "ou",
                     "une", "un", "merci", "bien", "oui", "non", "toujours", "apres demain"}
    # Rappel de la conversation
    RECAP_RE = re.compile(
        r"(?:de quoi (?:on|nous) (?:a |avons |avait |avions )?(?:parle|parlait|parlions|"
        r"discute|discutait)|on (?:parlait|a parle|discutait) de quoi|"
        r"resume (?:notre|la|cette) (?:conversation|discussion)|"
        r"qu'est ce que je (?:t'ai|vous ai) dit|tu te souviens de (?:ce que|notre|nos)|"
        r"rappelle moi (?:notre|la) (?:conversation|discussion)|notre historique|"
        r"historique de (?:la |notre )?(?:conversation|discussion))")
    # « quel est mon nom ? »
    MY_NAME_RE = re.compile(
        r"(?:quel est mon (?:nom|prenom)|c'est quoi mon (?:nom|prenom)|"
        r"comment je m'appelle|tu (?:connais|sais|te souviens de) mon (?:nom|prenom)|"
        r"qui suis je|tu te souviens de moi|tu sais qui je suis)")

    INTENT_LABELS = {"wikipedia": "Wikipédia", "web": "recherche web",
                     "base_locale": "ma mémoire", "calcul_resultat": "calcul",
                     "memoire": "mémorisation", "apprentissage": "apprentissage",
                     "nom_utilisateur": "votre nom", "inconnu": "—"}

    def _fresh_response(self, intent):
        """Une réponse pas encore utilisée dans la conversation (blagues, devinettes…)."""
        used = {t for r, t, _ in self.recent_history(80) if r == "bot"}
        pool = [r for r in intent["responses"] if self._fill(r) not in used]
        return self._fill(random.choice(pool or intent["responses"]))

    @staticmethod
    def _norm(text):
        return " ".join(normalize(text or "").split())

    def _intent_by_tag(self, tag):
        return next((i for i in self.intents if i["tag"] == tag), None)

    def _is_question(self, message):
        return message.rstrip().endswith("?") or bool(self.QUESTION_RE.match(self._norm(message)))

    def _addresses_bot(self, message):
        return bool(self.SECOND_PERSON_RE.search(self._norm(message)))

    def _known_words(self):
        key = (id(self.vocab), len(self.vocab))
        cache = getattr(self, "_known_cache", None)
        if not cache or cache[0] != key:
            known = set()
            for w in self.vocab:
                known.add(w)
                known.update(p for p in w.split("'") if p)
            self._known_cache = (key, known)
        return self._known_cache[1]

    def _unknown_words(self, message):
        """Mots significatifs jamais vus à l'entraînement (noms propres, nombres…)."""
        known = self._known_words()
        out = []
        for t in content_tokens(message):
            stem = t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t
            if t not in known and stem not in known:
                out.append(t)
        return out

    def _specific_question(self, message):
        """Vraie question de culture : interrogative, pas adressée à l'IA, mot précis."""
        return (self._is_question(message) and not self._addresses_bot(message)
                and bool(self._unknown_words(message)))

    # ----- sujet en cours (pour « il », « elle », « sa capitale »…) -----
    def _set_topic(self, topic):
        topic = re.sub(r"\s+", " ", topic or "").strip(" ?.!…,;:")
        if topic and topic != self.memory.get("topic"):
            self.memory.pop("wiki_shown", None)
        if topic:
            self.memory["topic"] = topic[:80]
            self.memory["topic_turn"] = self.memory.get("turn", 0)
            self._save_memory()

    def _context_topic(self):
        topic = self.memory.get("topic")
        if topic and self.memory.get("turn", 0) - self.memory.get("topic_turn", 0) <= 4:
            return topic
        return None

    def _last_bot(self):
        """Dernière réponse de l'IA dans la conversation : (texte, intention)."""
        for role, text, intent in reversed(self.recent_history(6)):
            if role == "bot":
                return text, intent
        return None, None

    def _last_user_knowledge_question(self):
        """Dernière question de l'utilisateur si l'IA y a répondu par une connaissance."""
        rows = self.recent_history(4)
        for i in range(len(rows) - 1, 0, -1):
            role, text, intent = rows[i]
            if role == "bot":
                prev_role, prev_text, _ = rows[i - 1]
                if intent in self.KNOWLEDGE_INTENTS and prev_role == "user":
                    return prev_text
                return None
        return None

    def _resolve_anaphora(self, message):
        """« quel âge a-t-il ? » + sujet « Alassane Ouattara » → « âge Alassane Ouattara »."""
        topic = self._context_topic()
        if not topic:
            return None
        n = self._norm(message)
        if self._is_dynamic_question(message) or self.NO_ANAPHORA_RE.search(n) \
                or self._addresses_bot(message):
            return None
        strong = self.ANAPHORA_STRONG_RE.search(n)
        weak = self.ANAPHORA_WEAK_RE.search(n)
        if not (strong or weak):
            return None
        drop = set(strong.group(0).split()) if strong else set()
        topic_toks = set(content_tokens(topic))
        words = []
        for w in re.findall(r"[0-9A-Za-zÀ-ÿ]+", message):
            nw = normalize(w).strip()
            if len(nw) < 3 or nw in SEARCH_STOP or nw in self.PRONOUNS \
                    or nw in drop or nw in topic_toks:
                continue
            words.append(w)
        if not strong:
            if len(words) > 2:
                return None  # la phrase a déjà son propre sujet
            if not (self._is_question(message) or n.startswith("et ")):
                return None
        # Question reformulée en langage naturel (pour le web) :
        # « quel âge a-t-il ? » → « quel âge a Alassane Ouattara »
        nat = message.strip().rstrip("?!.… ")
        nat = re.sub(r"^et\s+", "", nat, flags=re.I)
        nat = re.sub(r"-t-(?:il|elle|ils|elles|on)\b", "", nat, flags=re.I)
        nat = re.sub(r"-(?:il|elle|ils|elles)\b", "", nat, flags=re.I)
        nat = re.sub(r"\b(?:il|elle|ils|elles|lui|eux|y)\b", "", nat, flags=re.I)
        poss = {"son": "le", "sa": "la", "ses": "les", "leur": "le", "leurs": "les"}
        has_poss = bool(re.search(r"\b(?:son|sa|ses|leurs?)\b", nat, re.I))
        nat = re.sub(r"\b(?:son|sa|ses|leurs?)\b", lambda m: poss[m.group(0).lower()], nat,
                     flags=re.I)
        nat = re.sub(r"\s+", " ", nat).strip(" -")
        nat = f"{nat} de {topic}" if has_poss else f"{nat} {topic}"
        return {"topic": topic, "keywords": " ".join(words + [topic]).strip(),
                "natural": nat.strip()}

    def _resolve_ellipsis(self, message):
        """« et le Mali ? » → reprend la question précédente avec le nouveau sujet."""
        m = self.ELLIPSIS_RE.match(message.strip())
        if not m:
            return None
        entity = m.group(1).strip(" ?!.…")
        ent_norm = self._norm(entity)
        if not ent_norm or len(entity.split()) > 4 or ent_norm in self.ELLIPSIS_STOP \
                or ent_norm.split()[0] in self.ELLIPSIS_STOP:
            return None
        prev = self._last_user_knowledge_question()
        if not prev:
            return None
        prev = prev.strip().rstrip(" ?!.…")
        # 1) remplacer le dernier nom propre (« Niger », « Côte d'Ivoire »…)
        caps = list(re.finditer(
            r"[A-ZÀ-Ý][\wÀ-ÿ'\-]*(?:\s+(?:d'|de\s+|du\s+|des\s+|la\s+|le\s+)?"
            r"[A-ZÀ-Ý][\wÀ-ÿ'\-]*)*", prev))
        caps = [c for c in caps if c.start() > 0]
        if caps:
            c = caps[-1]
            return prev[:c.start()] + entity + prev[c.end():]
        # 2) sinon remplacer les derniers mots significatifs
        words = prev.split()
        idx = [i for i, w in enumerate(words)
               if len(normalize(w).strip()) >= 3 and normalize(w).strip() not in SEARCH_STOP]
        k = len(entity.split())
        if len(idx) < k:
            return None
        target = idx[-k:]
        new_words = [w for i, w in enumerate(words) if i not in target[1:]]
        new_words[target[0]] = entity
        return " ".join(new_words)

    # ----- âge calculé à partir de la date de naissance (Wikipédia) -----
    MOIS_NUM = {m: i + 1 for i, m in enumerate(
        ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout",
         "septembre", "octobre", "novembre", "decembre"])}
    BIRTH_RE = re.compile(r"\bn[ée]e?\s+le\s+(1er|\d{1,2})\s+([A-Za-zéèêûôà]+)\s+(\d{3,4})", re.I)
    DEATH_RE = re.compile(
        r"\b(?:mort|morte|d[ée]c[ée]d[ée]e?)\s+le\s+(1er|\d{1,2})\s+([A-Za-zéèêûôà]+)\s+(\d{3,4})",
        re.I)
    AGE_Q_RE = re.compile(r"\b(?:age|combien d'ans|ans a t il|ans a t elle)\b")

    def _age_line(self, title, extract):
        def parse(m):
            day = 1 if m.group(1).lower() == "1er" else int(m.group(1))
            month = self.MOIS_NUM.get(normalize(m.group(2)).strip())
            try:
                return datetime.date(int(m.group(3)), month, day) if month else None
            except ValueError:
                return None
        b = self.BIRTH_RE.search(extract or "")
        born = parse(b) if b else None
        if not born:
            return None
        d = self.DEATH_RE.search(extract)
        died = parse(d) if d else None
        end = died or datetime.date.today()
        age = end.year - born.year - ((end.month, end.day) < (born.month, born.day))
        if not 0 <= age <= 130:
            return None
        if died:
            return f"🕊️ {title} est décédé(e) à {age} ans ({b.group(0)}, {d.group(0)})."
        return f"🎂 {title} a {age} ans ({b.group(0)})."

    def _contextual_answer(self, core, ana):
        """Répond à une question qui renvoie au sujet précédent (« il », « sa »…)."""
        topic, kw, natural = ana["topic"], ana["keywords"], ana["natural"]
        hit = self._memory_lookup(kw)
        if hit:
            self._set_topic(topic)
            return {"reply": f"📚 Dans ma mémoire : {self._clean_md(hit['answer'])}",
                    "intent": "base_locale", "confidence": 0.9, "source": "base locale"}
        last_text, _ = self._last_bot()
        wiki = self.kb.wiki(topic, topic=topic)
        if wiki and self.AGE_Q_RE.search(self._norm(core)):
            line = self._age_line(wiki["title"], wiki["extract"])
            if line:
                self._set_topic(topic)
                return {"reply": f"{line}\n\n📖 {wiki['title']} — Wikipédia",
                        "intent": "wikipedia", "confidence": 0.95,
                        "source": "Wikipédia", "url": wiki["url"]}
        if wiki and re.search(r"\bou\b.*\bnee?\b|\bnee?\b.*\bou\b|lieu de naissance",
                              self._norm(core)):
            bp = re.search(r"\bn[ée]e?\s+(?:le\s+[^,;.]{3,30}?\s+)?[àa]\s+([A-ZÀ-Ý][\w'’\-]+"
                           r"(?:[\s\-](?:[A-ZÀ-Ý][\w'’\-]+|d[eu]s?|la|le))*)", wiki["extract"])
            if bp:
                self._set_topic(topic)
                return {"reply": f"📍 {wiki['title']} est né(e) à {bp.group(1).strip()}.\n\n"
                                 f"📖 {wiki['title']} — Wikipédia",
                        "intent": "wikipedia", "confidence": 0.95,
                        "source": "Wikipédia", "url": wiki["url"]}
        already = bool(wiki) and self._clean_md(wiki["extract"])[:80] in (last_text or "")
        # Une précision est demandée (« sa capitale », « où est-il né ») → le web
        if already or kw.strip() != topic.strip() or not wiki:
            web = self._web_lookup(natural, force=False)
            if web.get("reply"):
                self._set_topic(topic)
                return web
            alt = self.kb.wiki(kw, topic=kw)
            if alt and self._clean_md(alt["extract"])[:80] not in (last_text or ""):
                self._set_topic(topic)
                return {"reply": f"{self._clean_md(alt['extract'])}\n\n📖 {alt['title']} — Wikipédia",
                        "intent": "wikipedia", "confidence": 0.8,
                        "source": "Wikipédia", "url": alt["url"]}
        if wiki:
            self._set_topic(topic)
            return {"reply": f"{self._clean_md(wiki['extract'])}\n\n📖 {wiki['title']} — Wikipédia",
                    "intent": "wikipedia", "confidence": 0.85,
                    "source": "Wikipédia", "url": wiki["url"]}
        return None

    # ----- réponses de connaissance (mémoire → Wikipédia → web) -----
    def _knowledge_answer(self, query, topic=None, force_web=True, conf=1.0, keep_topic=None):
        if not content_tokens(topic or query):
            return None
        subject = keep_topic or self.kb._clean_query(topic or query)
        best = self._memory_lookup(query)
        # Question personnelle : seule MA mémoire peut répondre (pas Wikipédia)
        if not best and self.FIRST_PERSON_RE.search(self._norm(topic or query)):
            return None
        if best:
            self._set_topic(subject)
            return {"reply": f"📚 Dans ma mémoire : {self._clean_md(best['answer'])}",
                    "intent": "base_locale", "confidence": round(conf, 3),
                    "source": "base locale"}
        wiki = self.kb.wiki(query, topic=topic)
        if wiki:
            self._set_topic(keep_topic or wiki["title"])
            line = self._age_line(wiki["title"], wiki["extract"]) \
                if self.AGE_Q_RE.search(self._norm(query)) else None
            body = line or self._clean_md(wiki["extract"])
            return {"reply": f"{body}\n\n📖 {wiki['title']} — Wikipédia",
                    "intent": "wikipedia", "confidence": round(conf * 0.9, 3),
                    "source": "Wikipédia", "url": wiki["url"]}
        web = self._web_lookup(query, force=force_web)
        if web.get("intent") in ("web", "base_locale"):
            self._set_topic(subject)
        return web if web.get("reply") else None

    def _more_details(self, last_text):
        """La suite de l'article Wikipédia en cours, puis le web."""
        topic = self._context_topic()
        if not topic:
            return None
        wiki = self.kb.wiki(topic, topic=topic)
        full = (wiki or {}).get("full") or ""
        shown = self.memory.get("wiki_shown", {})
        if wiki and full:
            start = shown.get("end", 0) if shown.get("title") == wiki["title"] else 0
            if not start:
                # l'intro vient d'être affichée ? → on enchaîne après ; sinon on la montre
                head = self._clean_md(wiki["extract"]).rstrip("…").strip()
                seen = " ".join(t for r, t, _ in self.recent_history(12) if r == "bot")
                if head[:60] in seen and full.startswith(head[:60]):
                    start = len(head)
            rest = full[start:].strip()
            if len(rest) > 40:
                chunk = rest[:600]
                if len(rest) > 600:
                    stop = max(chunk.rfind(". "), chunk.rfind("! "), chunk.rfind("? "))
                    chunk = chunk[:stop + 1] if stop > 150 else chunk.rstrip() + "…"
                self.memory["wiki_shown"] = {"title": wiki["title"],
                                             "end": start + (len(full[start:]) - len(rest))
                                             + len(chunk.rstrip("…"))}
                self._set_topic(topic)
                return {"reply": f"{chunk}\n\n📖 {wiki['title']} — Wikipédia (suite)",
                        "intent": "wikipedia", "confidence": 0.9,
                        "source": "Wikipédia", "url": wiki["url"], "contexte": topic}
        web = self._web_lookup(topic, force=False)
        if web.get("reply") and self._clean_md(web["reply"])[:80] not in (last_text or ""):
            self._set_topic(topic)
            return {**web, "contexte": topic}
        return {"reply": f"C'est tout ce que j'ai sur « {topic} » pour le moment 🙂 "
                         f"Posez-moi une question plus précise !",
                "intent": "contexte", "confidence": 0.6}

    # ----- relances courtes -----
    def _followup(self, message):
        n = self._norm(message)
        last_text, last_intent = self._last_bot()
        if not last_intent:
            return None
        # « encore ! » → une autre réponse du même contexte
        if self.MORE_RE.match(n):
            # « mdr » puis « encore » → une autre blague
            if last_intent == "rire":
                last_intent = "blague"
            if last_intent in self.SOCIAL_TAGS:
                return {"reply": "Encore quoi ? 😄 Je peux raconter une blague, poser une "
                                 "devinette, partager un proverbe ou un fait insolite !",
                        "intent": "contexte", "confidence": 0.8}
            it = self._intent_by_tag(last_intent)
            if it and len(it["responses"]) >= 2:
                self.memory["last_intent"] = last_intent
                return {"reply": self._fresh_response(it), "intent": last_intent,
                        "confidence": 0.95, "contexte": last_intent}
            if last_intent in self.KNOWLEDGE_INTENTS | {"contexte"}:
                more = self._more_details(last_text)
                if more:
                    return more
        if self.DETAIL_RE.match(n) and last_intent in self.KNOWLEDGE_INTENTS | {"contexte"}:
            more = self._more_details(last_text)
            if more:
                return more
        # « et toi ? » → l'avis de l'IA sur le sujet en cours
        if self.ET_TOI_RE.match(n):
            it = self._intent_by_tag(last_intent)
            if it and it.get("et_toi"):
                return {"reply": self._fill(random.choice(it["et_toi"])),
                        "intent": last_intent, "confidence": 0.95,
                        "contexte": last_intent}
        return None

    def _recap(self):
        rows = self.session_history(400)
        pairs, pending = [], None
        for role, text, intent in rows:
            if role == "user":
                pending = text
            elif role == "bot" and pending is not None:
                pairs.append((pending, intent))
                pending = None
        if not pairs:
            return "Nous venons juste de commencer à discuter 🙂"
        lines = [f"🧵 Notre conversation ({len(pairs)} échange(s) en mémoire) :"]
        for text, intent in pairs[-8:]:
            label = self.INTENT_LABELS.get(intent) or (intent or "—").replace("_", " ")
            short = text if len(text) <= 60 else text[:57] + "…"
            lines.append(f"• « {short} » → {label}")
        topic = self._context_topic()
        if topic:
            lines.append(f"Sujet en cours : {topic}")
        return "\n".join(lines)

    def respond(self, message: str):
        """Point d'entrée : compte les tours, gère l'historique, délègue au moteur."""
        message = (message or "").strip()
        if not message:
            return {"reply": "Écrivez-moi un message 😊", "intent": None, "confidence": 0.0}
        self.memory["turn"] = self.memory.get("turn", 0) + 1
        self._trace = []
        result = None
        # Cerveau principal : le grand modèle, s'il est configuré.
        # Les outils (calcul, bac à sable, recherche) restent prioritaires :
        # ils donnent un résultat exact, pas une approximation.
        if self._llm_configured() and not self._is_tool_task(message):
            result = self._llm_answer(message)
        if result is None:
            result = self._respond_inner(message)
        if isinstance(result, dict):
            # traçabilité : repli local si le grand modèle a échoué
            for evt in (getattr(self, "_trace", []) or []):
                result.setdefault("trace", []).append(evt)
            result.setdefault("outil", self._outil_de(result))
        self._save_memory()
        self._add_history("user", message)
        self._add_history("bot", result.get("reply", ""), result.get("intent"))
        return result

    def _respond_inner(self, message: str):
        n = self._norm(message)

        # Apprendre le nom de l'utilisateur
        m = self.NAME_RE.search(message)
        if m:
            name = m.group(1).strip(" .,!").split()[0][:20]
            self.memory["name"] = name
            self._save_memory()
            return {"reply": f"Enchanté {name} ! 🤝 Je retiendrai votre nom.",
                    "intent": "nom_utilisateur", "confidence": 1.0}

        # Mémoriser un fait dans la base infinie : "retiens que …"
        m = self.FACT_RE.match(message)
        if m:
            fact = m.group(1).strip()
            if len(fact) < 3:
                return {"reply": "Que faut-il retenir ? Écrivez : « retiens que … » 📝",
                        "intent": "memoire", "confidence": 1.0}
            self.kb.add_fact(fact, fact, source="utilisateur")
            return {"reply": f"C'est noté ! 🧠 J'ai mémorisé : « {fact} » "
                             f"(base : {self.kb.count()} faits)",
                    "intent": "memoire", "confidence": 1.0}

        # Question factuelle d'actualité (prix, cours, taux, population…) :
        # une réponse toute faite serait fausse → recherche multi-étapes.
        if self.PRICE_RE.search(n) and not compute(message):
            res = self._fact_question(message)
            if res:
                return res

        # Tâche de calcul / traitement de données → bac à sable Python, tout de suite
        if self._wants_sandbox(message):
            out = self._sandbox_answer(message, silent_fail=True)
            if out:
                return out

        # Enseigner via le chat : "apprends phrase = réponse"
        m = re.match(r"^(?:apprends?|enseigne[rz]?)\s+(.+?)\s*(?:=|:|→)\s*(.+)$",
                     message.strip(), re.I)
        if m:
            phrase, reponse = m.group(1).strip(), m.group(2).strip()
            res = self.teach([phrase], reponse)
            if res.get("ok"):
                return {"reply": f"🧠 J'ai appris : « {phrase} » → « {reponse} »",
                        "intent": "apprentissage", "confidence": 1.0}
            return {"reply": res.get("error", "Impossible d'apprendre cela 😕"),
                    "intent": "apprentissage", "confidence": 1.0}

        # Consulter la base : "base" ou "ma base"
        if re.match(r"^(?:ma\s+)?base$", message.strip(), re.I):
            facts = self.kb.recent(10)
            lines = [f"🗂️ {self.kb.count()} fait(s) en mémoire :"]
            if facts:
                lines += [f"• {f['question']}" for f in facts]
            else:
                lines.append("Encore vide — dites « retiens que … »")
            return {"reply": "\n".join(lines), "intent": "base", "confidence": 1.0}

        # Mémoire de la conversation : « quel est mon nom ? », « de quoi on parlait ? »
        if self.MY_NAME_RE.search(n):
            name = self.memory.get("name")
            reply = (f"Vous vous appelez {name} 😊 Je ne l'oublie pas !" if name else
                     "Je ne connais pas encore votre nom… Dites-moi « je m'appelle … » 🙂")
            return {"reply": reply, "intent": "memoire_nom", "confidence": 1.0}
        if self.RECAP_RE.search(n):
            return {"reply": self._recap(), "intent": "recap", "confidence": 1.0}

        # Relances : « encore », « une autre », « et toi ? »
        follow = self._followup(message)
        if follow:
            return follow

        # Calculatrice : « combien font 12 x 7 », « 15% de 2000 », « racine de 144 »
        calc = compute(re.sub(r"^et\s+", "", message.strip(), flags=re.I))
        if not calc and self.memory.get("last_calc") is not None:
            last_text, last_bot_intent = self._last_bot()
            cm = self.CALC_CHAIN_RE.match(n)
            if cm and last_bot_intent == "calcul_resultat":
                verb = n.split()[1 if n.startswith("et ") else 0]
                op = ("plus " if verb.startswith(("ajout", "rajout", "addition")) else
                      "moins " if verb.startswith(("enlev", "retir", "soustr", "ote")) else "")
                rest = message.strip()
                rest = re.sub(r"^(?:et\s+)?(?:si\s+(?:on|j'|je)\s*)?(?:(?:ajoute|rajoute|additionne|"
                              r"enl[eè]ve|retire|soustrai[st]?|[oô]te)s?\s+)?", "", rest, flags=re.I)
                calc = compute(f"{self.memory['last_calc']} {op}{rest}")
        # Calcul complexe : la calculatrice simple ne suffit pas → bac à sable Python
        if not calc and code_writer.looks_like_code_question(message) \
                and len(content_tokens(message)) >= 3 and not self._is_smalltalk(message):
            sandbox = self._sandbox_answer(message, silent_fail=True)
            if sandbox and sandbox.get("reply"):
                return sandbox
        if calc:
            expr, value = calc
            raw = value.replace(" ", "").replace(",", ".")
            self.memory["last_calc"] = raw if re.fullmatch(r"-?\d+(?:\.\d+)?", raw) else None
            return {"reply": f"🧮 {expr} = {value}", "intent": "calcul_resultat",
                    "confidence": 1.0}

        # Recherche multi-étapes demandée : « recherche approfondie sur … »
        m = self.DEEP_RE.match(message)
        if m:
            topic = (m.group(1) or m.group(2) or "").strip(" :?!.")
            if len(content_tokens(topic)) >= 1:
                return self._deep_answer(topic)
            return {"reply": ("Sur quoi porte l'enquête ? Écrivez par exemple :\n"
                              "« recherche approfondie sur le prix du cacao en Côte d'Ivoire » 🔎"),
                    "intent": "recherche_profonde_aide", "confidence": 1.0}

        # Écrire et exécuter un programme Python : « écris un programme qui … »
        m = self.CODE_RE.match(message)
        if m:
            task = (m.group(1) or message).strip(" :?!.")
            out = self._sandbox_answer(task, original=message)
            if out:
                return out

        # Recherche web forcée : "cherche sur le web …"
        wm = self.WEB_RE.match(message)
        if wm:
            topic = wm.group(1).strip()
            # Sujet vide ou trop vague ("web", "sur le web") → demander quoi chercher
            if len(content_tokens(topic)) == 0 or topic.lower().strip() in (
                    "web", "sur le web", "sur web", "internet"):
                return {"reply": ("Que voulez-vous rechercher ? Écrivez par exemple :\n"
                                  "« cherche sur le web météo Korhogo » 🔍"),
                        "intent": "web_aide", "confidence": 1.0, "source": "web"}
            res = self._web_lookup(topic, force=True)
            if res.get("intent") in ("web", "base_locale"):
                self._set_topic(self.kb._clean_query(topic))
            return res

        # « tu sais où se trouve… », « dis-moi qui… » → on garde la vraie question
        core = message
        pm = self.POLITE_PREFIX_RE.match(message)
        if pm and len(message.strip()) > pm.end() + 2:
            core = message[pm.end():].strip()

        # Contexte : « quel âge a-t-il ? », « et sa capitale ? » → sujet précédent
        ana = self._resolve_anaphora(core)
        if ana:
            ans = self._contextual_answer(core, ana)
            if ans:
                return {**ans, "contexte": ana["topic"]}

        # Réponses instantanées du corpus (capitales, monnaies, continents) — 0 ms
        fast = facts_engine.ENGINE.answer(core)
        if fast:
            return fast

        # « et à Abidjan ? » juste après une météo → météo de cette ville
        last_text0, last_intent0 = self._last_bot()
        if last_intent0 == "meteo_direct" and re.match(r"^et\s+", n) and len(n.split()) <= 5:
            w = self._weather_answer(core, use_context=True)
            if w:
                return {**w, "contexte": "météo"}

        # Météo explicite (« météo Paris demain ») avant le classifieur
        if self.WEATHER_RE.search(n) and not self._addresses_bot(message):
            w = self._weather_answer(core)
            if w:
                return w

        # Contexte : « et le Mali ? » → même question, nouveau sujet
        reformulated = self._resolve_ellipsis(core)
        if reformulated and not getattr(self, "_in_ellipsis", False):
            self._in_ellipsis = True
            try:
                res = self._respond_inner(reformulated)
            finally:
                self._in_ellipsis = False
            if res.get("intent") != "inconnu":
                return {**res, "contexte": reformulated}

        # « tu connais Korhogo ? » → connaissance si le sujet est précis
        kp = self.KNOW_PREFIX_RE.match(message.strip())
        if kp:
            subj = kp.group(1).strip()
            precise = self._unknown_words(subj) or re.search(r"(?:^|\s)[A-ZÀ-Ý]", subj)
            if precise and not self._addresses_bot(subj):
                ans = self._knowledge_answer(subj, topic=subj, conf=0.95)
                if ans:
                    return ans

        # « quand le Mali a-t-il été indépendant ? » → phrase datée de l'article
        if online_answers.TIME_Q_RE.match(core.strip()):
            try:
                when = online_answers._when_answer(core.strip())
            except Exception:
                when = None
            if when and when.get("score", 0) >= 0.55:
                self._set_topic(when.get("title") or "")
                try:
                    self.kb.add_fact(core.strip(" ?.!…"), self._clean_md(when["answer"]),
                                     source="cours")
                except Exception:
                    pass
                return {"reply": f"{self._clean_md(when['answer'])}\n\n🌐 {when['source']}",
                        "intent": "date_evenement", "confidence": 0.85,
                        "source": when["source"], "url": when.get("url")}

        # « comment dit-on merci en anglais ? » → traduction en ligne
        tr = online_answers._translation_answer(core.strip())
        if tr:
            from online_answers import _strip_caps
            return {"reply": _strip_caps(tr["answer"]) + "\n\n🌐 MyMemory (traduction)",
                    "intent": "traduction", "confidence": 0.9,
                    "source": tr["source"], "url": tr.get("url")}

        # « comment faire le garba ? » → mémoire puis web (meilleur pour les tutoriels)
        hm = self.HOWTO_RE.match(core.strip())
        if hm and content_tokens(hm.group(1) or "") and not self._addresses_bot(hm.group(1)):
            hit = self._memory_lookup(core)
            if hit:
                return {"reply": f"📚 Dans ma mémoire : {self._clean_md(hit['answer'])}",
                        "intent": "base_locale", "confidence": 1.0, "source": "base locale"}
            web = self._web_lookup(core.strip(" ?!."), force=False)
            if web.get("reply"):
                self._set_topic(hm.group(1))
                return web
            # Web indisponible → au moins la fiche Wikipédia du sujet (« garba »)
            subj = re.sub(r"^(?:les|le|la|une|un|des|du|de)\s+|^[dl]['’]", "",
                          hm.group(1).strip(" ?!."), flags=re.I)
            if len(content_tokens(subj)) <= 3:
                wiki = self.kb.wiki(subj, topic=subj)
                if wiki:
                    self._set_topic(wiki["title"])
                    return {"reply": f"{self._clean_md(wiki['extract'])}\n\n📖 {wiki['title']} — "
                                     f"Wikipédia\n(Pour la recette détaillée : « cherche sur le web "
                                     f"{core.strip(' ?!.')} »)",
                            "intent": "wikipedia", "confidence": 0.8,
                            "source": "Wikipédia", "url": wiki["url"]}

        # Questions de connaissance → base locale puis Wikipédia puis le web
        km = self.KNOWLEDGE_Q_RE.match(core)
        if km and not self._is_dynamic_question(core):
            topic = km.group(1).strip(" ?.!…")
            if not self._addresses_bot(topic):
                ans = self._knowledge_answer(core, topic=topic, conf=1.0)
                if ans:
                    return ans

        tag, conf = self.predict(message)
        last_text, last_bot_intent = self._last_bot()

        # Petit contexte : "et toi ?" après "comment ça va ?"
        if tag in (None, "et_toi") and last_bot_intent == "comment_ca_va" and \
                n in ("et toi", "et vous", "toi", "vous", "et toi comment ca va"):
            tag, conf = "et_toi", max(conf, 0.9)

        if tag and conf >= CONFIDENCE_THRESHOLD:
            intent = self._intent_by_tag(tag)
            if intent:
                # La météo demande du temps réel → DuckDuckGo + Jina Reader
                if tag == "meteo":
                    w = self._weather_answer(message)
                    if w:
                        return w
                    web = self._web_lookup("météo " + message, force=False)
                    if web.get("reply"):
                        return web
                # « quel est ton sport préféré ? », « tu aimes la musique ? » → son avis
                if intent.get("et_toi") and self._addresses_bot(message) and re.search(
                        r"\b(?:prefere|preferee|preferes|preferer|aimes|adores|kiffes|penses)\b", n):
                    return {"reply": self._fill(random.choice(intent["et_toi"])),
                            "intent": tag, "confidence": round(conf, 3)}
                # Question précise sur un sujet (« où se trouve Korhogo ? ») :
                # une vraie réponse vaut mieux qu'une réponse générique
                if tag not in self.DYNAMIC_TAGS and not tag.startswith("appris_") \
                        and self._specific_question(message):
                    ans = self._knowledge_answer(message, force_web=False, conf=0.85)
                    if ans:
                        return ans
                reply = self._fresh_response(intent)
                self.memory["last_intent"] = tag
                self._save_memory()
                return {"reply": reply, "intent": tag, "confidence": round(conf, 3)}

        # Dernier recours : base locale → Wikipédia → DuckDuckGo + Jina Reader
        if content_tokens(message):
            if len(content_tokens(message)) >= 2:
                ans = self._knowledge_answer(message, force_web=False, conf=0.8)
            else:
                best = self._memory_lookup(message)
                ans = ({"reply": f"📚 Dans ma mémoire : {self._clean_md(best['answer'])}",
                        "intent": "base_locale", "confidence": 0.8,
                        "source": "base locale"} if best else None)
            if ans:
                self.memory["last_intent"] = None
                return ans

        # Phrase incompréhensible (« xyzabc ») : inutile d'aller sur le web
        if online_answers.looks_like_gibberish(message):
            self.memory["last_intent"] = None
            self._save_memory()
            short = message if len(message) <= 40 else message[:40].rstrip() + "…"
            return {"reply": ("Je ne suis pas sûr de comprendre 😅 Apprenez-moi la réponse : "
                              f"« apprends {short} = votre réponse »"),
                    "intent": "inconnu", "confidence": 0.0}

        # Dernier filet : elle va apprendre en ligne, tout de suite, puis répond
        learned = self._online_learn(message)
        if learned:
            return learned

        # Fallback : pas compris → proposer de l'apprendre directement dans le chat
        self.memory["last_intent"] = None
        self._save_memory()
        short = message if len(message) <= 40 else message[:40].rstrip() + "…"
        return {
            "reply": ("Je ne suis pas sûr de comprendre 😅 Apprenez-moi la réponse : "
                      f"« apprends {short} = votre réponse »"),
            "intent": "inconnu",
            "confidence": round(conf, 3),
        }

    # ---------- questions factuelles d'actualité ----------
    def _fact_question(self, message):
        """Prix, cours, taux, population : on cherche le chiffre, on ne devine pas."""
        sujet = self._fact_subject(message)
        # 1) un chiffre mémorisé il y a moins de 6 h ? on le donne
        try:
            hit = self.kb.lookup(sujet, max_age_hours=6)
        except TypeError:
            hit = None
        except Exception:
            hit = None
        if hit and re.search(r"\d", hit.get("answer") or ""):
            return {"reply": "📚 " + self._clean_md(hit["answer"]),
                    "intent": "fait_recent", "confidence": 0.95, "source": "base locale"}

        # 2) le web d'abord : c'est la seule source fraîche pour un prix
        self._mark("recherche web", sujet)
        res = self._extract_with_llm(sujet, self._deep_answer(sujet))
        if isinstance(res, dict) and res.get("intent") == "recherche_profonde" \
                and re.search(r"\d{2,}", res.get("reply", "")) and not res.get("sans_chiffre"):
            return res

        # 3) le web n'a rien donné : le grand modèle, mais avec un avertissement
        #    honnête sur la date de ses connaissances
        if self._llm_configured():
            direct = self._llm_fact_answer(sujet)
            if direct:
                direct["reply"] = ("⚠️ Le web n'a pas répondu : voici ce que je sais de ma "
                                   "mémoire d'entraînement — **cela peut dater**. Pour un prix "
                                   "du jour, fiez-vous à une source en direct.\n\n"
                                   + direct["reply"])
                direct["source"] = direct["source"] + " (mémoire, non vérifié)"
                return direct
        if res.get("intent") == "recherche_profonde":
            # On n'accepte la réponse que si elle contient le chiffre attendu
            if re.search(r"\d{2,}", res.get("reply", "")) and not res.get("sans_chiffre"):
                return res

        # 4) échec : on le dit franchement, avec le lien de recherche
        lien = "https://duckduckgo.com/?q=" + quote_plus(sujet)
        return {"reply": ("Je n'ai pas réussi à trouver le chiffre exact pour « %s » "
                          "à l'instant (la source n'a pas répondu ou n'a rien donné de net).\n\n"
                          "Je préfère vous le dire plutôt que d'inventer. Réessayez dans un "
                          "instant, ou cherchez directement :\n%s" % (sujet, lien)),
                "intent": "fait_introuvable", "confidence": 0.2, "source": "recherche",
                "link": lien}

    def _llm_fact_answer(self, sujet):
        """Petite question factuelle : réponse directe du grand modèle, ou rien."""
        try:
            cfg = llm_bridge.load_config()
            msgs = [
                {"role": "system", "content":
                 "Tu réponds à une question factuelle en français. Donne le chiffre "
                 "précis avec son unité et sa devise, puis une phrase de contexte et la "
                 "période concernée. Si tu n'es pas certain du chiffre exact, commence "
                 "ta réponse par « INCERTAIN : » et explique en une phrase."},
                {"role": "user", "content": sujet + " ?"},
            ]
            res = llm_bridge.chat(msgs, cfg=cfg, timeout=25)
        except Exception:
            return None
        if not res.get("ok"):
            return None
        txt = (res.get("reply") or "").strip()
        if not txt or txt.upper().startswith("INCERTAIN"):
            return None
        if not re.search(r"\d", txt):
            return None
        return {"reply": txt, "intent": "fait_actuel", "confidence": 0.9,
                "source": "%s · %s" % (res.get("provider"), res.get("model"))}

    def _extract_with_llm(self, sujet, res):
        """Les passages lus sont confiés au grand modèle : il en extrait la réponse."""
        if not isinstance(res, dict) or res.get("intent") != "recherche_profonde":
            return res
        # Si les pages contiennent déjà le chiffre ET que la réponse locale est
        # pertinente, inutile de payer un appel : on garde le résultat du web.
        if res.get("has_quantity") and not res.get("sans_chiffre"):
            pass  # on tente quand même l'extraction : elle est plus précise
        passages = res.get("passages") or []
        if not self._llm_configured() or not passages:
            return res
        try:
            cfg = llm_bridge.load_config()
            extrait = "\n---\n".join(str(x)[:700] for x in passages[:6])
            msgs = [
                {"role": "system", "content":
                 "Tu lis des extraits de pages web et tu réponds à la question de "
                 "l'utilisateur UNIQUEMENT avec ce qu'ils contiennent. Cite le chiffre "
                 "exact quand la question en demande un, avec son unité. Si les extraits "
                 "ne contiennent pas la réponse, réponds exactement : « Je ne trouve pas "
                 "cette information dans les pages lues. » N'invente jamais un chiffre."},
                {"role": "user", "content":
                 "Question : " + sujet + "\n\nExtraits :\n" + extrait},
            ]
            out = llm_bridge.chat(msgs, cfg=cfg, timeout=30)
        except Exception:
            return res
        if not out.get("ok"):
            return res
        txt = (out.get("reply") or "").strip()
        if not txt or "Je ne trouve pas cette information" in txt:
            return res
        # Une question chiffrée exige un chiffre dans la réponse du modèle ;
        # sinon on garde la réponse issue des pages (pas d'à-peu-près).
        if res.get("needed_quantity") and not re.search(r"\d{2,}", txt):
            return res
        # Et il doit parler du sujet (pas d'un autre marché)
        toks = [t for t in content_tokens(sujet) if len(t) > 3]
        if toks and not any(t in txt.lower() for t in toks):
            return res
        srcs = res.get("sources") or []
        tail = ""
        if srcs:
            tail = "\n\nSources :\n" + "\n".join(
                "• %s — %s" % (x["title"][:70], x["url"]) for x in srcs[:3])
        return {"reply": "🔎 " + txt + tail, "intent": "recherche_profonde",
                "confidence": max(res.get("score", 0.6), 0.85),
                "source": "recherche + lecture par le grand modèle",
                "sources": [x["url"] for x in srcs[:5]],
                "etapes": res.get("steps") or []}

    def _fact_subject(self, message):
        """« quelle est le prix du cacao » → « prix du cacao »."""
        t = re.sub(r"^\s*(?:s'?il\s+(?:te|vous)\s+pla[iî]t\s*[,:]?\s*)", "", message, flags=re.I)
        t = re.sub(r"^\s*(?:dis[- ]moi|dites[- ]moi|peux[- ]tu me dire|pouvez[- ]vous me dire)\s*"
                   r"(?:combien|quel(?:le)?|quand|qui|o[ùu]|comment)?\s*", "", t, flags=re.I)
        t = re.sub(r"^\s*(?:quel(?:le)?\s+est\s+|quels?\s+sont\s+|c'?est\s+quoi\s+|"
                   r"combien\s+co[ûu]te\s+|combien\s+vaut\s+|combien\s+coute\s+)", "", t, flags=re.I)
        t = re.sub(r"^\s*(?:le|la|les|l')\s+", "", t, flags=re.I)
        t = re.sub(r"\s*[?!.…]+\s*$", "", t).strip()
        return t or message.strip()

    # ---------- traçabilité des outils employés ----------
    def _mark(self, outil, detail=None):
        try:
            self._trace.append({"outil": outil, "detail": str(detail)[:80] if detail else None})
        except Exception:
            pass

    @staticmethod
    def _outil_de(result):
        it = str(result.get("intent") or "")
        src = str(result.get("source") or "")
        if it == "bac_a_sable":
            return "bac à sable Python"
        if it in ("recherche_profonde", "fait_actuel", "fait_recent", "fait_introuvable"):
            return "recherche multi-étapes"
        if it == "grand_modele":
            return "grand modèle"
        if "repli local" in src:
            return "cerveau local (repli)"
        if it.startswith("auto_"):
            return "connaissance apprise"
        if src:
            return src
        if it in ("salutations", "identite", "blague", "devinette", "calcul_resultat"):
            return "cerveau local"
        return "cerveau local"

    # ---------- grand modèle de langage (le « vrai cerveau ») ----------
    def _llm_configured(self):
        try:
            return llm_bridge.is_enabled()
        except Exception:
            return False

    def _is_tool_task(self, message):
        """Les outils maison répondent mieux qu'un grand modèle : on les garde."""
        m = message or ""
        if compute(re.sub(r"^et\s+", "", m.strip(), flags=re.I)):
            return True
        if self._wants_sandbox(m):
            return True
        if self.DEEP_RE.match(m) or self.CODE_RE.match(m):
            return True
        # prix, cours, population… : le web frais d'abord, jamais la mémoire du modèle
        if self.PRICE_RE.search(self._norm(m)) and not compute(m):
            return True
        if self.WEB_RE.match(m):
            return True
        if self.NAME_RE.search(m) or self.FACT_RE.match(m):
            return True   # mémoire et apprentissage : c'est le socle local
        return False

    @staticmethod
    def _pertinent(question, reponse):
        """La réponse parle-t-elle vraiment du sujet de la question ?"""
        import re as _re
        vides = {"qui", "est", "quel", "quelle", "le", "la", "les", "du", "de", "des",
                 "en", "au", "aux", "un", "une", "combien", "pourquoi", "comment",
                 "quand", "son", "sa", "ses", "ce", "cette", "quoi", "dans", "pour",
                 "avec", "sur", "que", "qu", "d", "l", "s", "et", "ou", "a"}
        mots = [m for m in _re.findall(r"[\wàâäéèêëîïôöùûüç'-]{4,}",
                                       (question or "").lower()) if m not in vides]
        if not mots:
            return True
        cible = (reponse or "").lower()
        trouves = sum(1 for m in mots if m[:6] in cible)
        return trouves >= max(1, len(mots) // 3)

    def _llm_answer(self, message):
        """Réponse du grand modèle, enrichie du contexte de l'IA locale."""
        try:
            history = self.recent_history(10)
            system_extra = self._llm_context()
            cfg = llm_bridge.load_config()
            msgs = llm_bridge.build_messages(message, history, cfg)
            if system_extra:
                msgs[0]["content"] = msgs[0]["content"] + "\n\n" + system_extra
            # question d'actualité : on va lire le web AVANT de répondre
            if llm_bridge.a_besoin_d_actualite(message):
                self._mark("recherche fraîche", "lecture du web")
                frais = llm_bridge.infos_fraiches(message)
                if frais:
                    msgs[0]["content"] = msgs[0]["content"] + "\n\n" + frais
            # priorité au gratuit : NVIDIA d'abord, puis payant si le quota est épuisé
            gratuit = None
            if os.environ.get("MON_IA_GRATUIT_D_ABORD", "1") == "1":
                cfg_g = llm_bridge.cfg_gratuit()
                essai = llm_bridge.chat(msgs, cfg=cfg_g)
                if essai.get("ok"):
                    gratuit = essai
                else:
                    err = (essai.get("error") or "").lower()
                    if "free-models-per-day" in err:
                        self.memory["quota_gratuit_epuise"] = time.strftime("%Y-%m-%d")
            res = gratuit if gratuit else llm_bridge.chat(msgs, cfg=cfg)
        except Exception as e:
            return None
        if not res.get("ok"):
            # Échec du grand modèle : on ne laisse pas l'utilisateur sans réponse,
            # on répond avec le socle local, et on le signale une seule fois.
            self._mark("repli local", res.get("error"))
            self.memory["llm_panne"] = self.memory.get("llm_panne", 0) + 1
            self._save_memory()
            fallback = self._respond_inner(message)
            # une réponse hors sujet est pire qu'un aveu : on la remplace
            if (isinstance(fallback, dict) and fallback.get("reply")
                    and not self._pertinent(message, fallback.get("reply"))):
                fallback = {
                    "reply": ("Je n'ai pas de source fiable et à jour pour répondre à "
                              "cette question pour le moment.\n\n"
                              "Raison technique : les modèles sont temporairement "
                              "indisponibles (quota gratuit épuisé, %s).\n\n"
                              "Ce que je peux faire tout de suite :\n"
                              "• reformulez autrement, je tenterai une autre voie ;\n"
                              "• les calculs, la mémoire locale et la recherche web "
                              "continuent de fonctionner, eux."
                              % (res.get("error") or "service saturé")),
                    "intent": "indisponible", "confidence": 0.1,
                    "source": "aucune source fiable",
                }
            if isinstance(fallback, dict) and fallback.get("reply"):
                note = ""
                if self.memory["llm_panne"] in (1, 5, 20):
                    note = (f"\n\n⚠️ Le grand modèle ({res.get('provider') or 'configuré'}) "
                            f"n'a pas répondu : {res.get('error')}.\n"
                            "Je réponds avec mon cerveau local. Vérifiez la clé dans "
                            "« Réglages » (ou repassez en mode local).")
                fallback = dict(fallback)
                fallback["reply"] = fallback["reply"] + note
                fallback["source"] = "cerveau local (grand modèle indisponible)"
            return fallback
        self._mark("grand modèle", res.get("model"))
        self.memory["llm_panne"] = 0
        self._judge_topic(message)
        self._save_memory()
        modele = str(res.get("model") or "")
        etiquette = ("grand modèle gratuit · " if ":free" in modele
                     else "grand modèle · ") + modele
        return {"reply": res["reply"], "intent": "grand_modele", "confidence": 0.97,
                "source": etiquette, "usage": res.get("usage")}

    def _llm_context(self):
        """Ce que le grand modèle doit savoir de la mémoire locale."""
        bits = []
        name = self.memory.get("name")
        if name:
            bits.append(f"Le prénom de votre utilisateur est {name}.")
        topic = self._context_topic()
        if topic:
            bits.append(f"Sujet de la conversation en cours : {topic}.")
        try:
            facts = self.kb.recent(6)
            if facts:
                lignes = " | ".join(str(f.get("answer") or f.get("fact") or "")[:120]
                                    for f in facts[:5] if f)
                if lignes:
                    bits.append("Faits récents mémorisés (à réutiliser si utile) : " + lignes)
        except Exception:
            pass
        return ("\n".join(bits)).strip()

    def _judge_topic(self, message):
        """Retient le sujet pour garder le fil de la conversation."""
        try:
            toks = [t for t in content_tokens(message) if len(t) > 3]
            if toks:
                self._set_topic(" ".join(toks[:4]))
        except Exception:
            pass

    # ---------- bac à sable Python (Code Interpreter) ----------
    def _sandbox_answer(self, task, original=None, silent_fail=False):
        """Écrit un programme, l'exécute, corrige si besoin, et répond."""
        try:
            res = code_writer.answer_with_code(task or original or "", timeout=8.0)
        except Exception:
            res = {"ok": False}
        if res.get("ok"):
            code = (res.get("code") or "").strip()
            shown = code if len(code) <= 700 else code[:700].rstrip() + "\n…"
            self.memory["last_code"] = shown
            self._set_topic("programme python")
            self._save_memory()
            essais = res.get("essais", 1)
            note = ("\n\n🐍 Programme Python exécuté (%.2f s" % (res.get("elapsed") or 0)
                    + (", %d essai(s)" % essais if essais > 1 else "") + ")")
            return {"reply": res["reply"] + note, "intent": "bac_a_sable",
                    "confidence": 0.99, "source": "bac à sable python",
                    "code": shown, "family": res.get("famille")}
        if silent_fail:
            return None
        err = (res.get("erreur") or "je n'ai pas su écrire ce programme").strip()
        return {"reply": ("J'ai essayé d'écrire un programme mais il a échoué : %s\n\n"
                          "Reformulez la demande (par exemple : « moyenne des notes 12, 15, 9, 18 »). 🐍"
                          % err), "intent": "bac_a_sable_echec", "confidence": 0.5}

    # ---------- recherche multi-étapes (Deep Research) ----------
    def _deep_answer(self, topic):
        """Boucle de recherche : cherche, lit, constate ce qui manque, relance."""
        try:
            res = deep_research.research(topic, max_seconds=22.0)
        except Exception as e:
            return {"reply": ("La recherche approfondie n'a pas pu aboutir (%s). "
                              "Réessayez dans un instant. 🔎" % type(e).__name__),
                    "intent": "recherche_profonde_echec", "confidence": 0.3}
        if not res.get("answer"):
            return {"reply": ("J'ai lancé plusieurs recherches mais je n'ai rien trouvé de solide "
                              "sur « %s ».\nEssayez d'autres mots, ou demandez-moi "
                              "« cherche sur le web … ». 🔎" % topic),
                    "intent": "recherche_profonde_vide", "confidence": 0.2,
                    "etapes": res.get("steps", [])}
        steps = res.get("steps", [])
        sources = res.get("sources", [])
        manque_chiffre = bool(res.get("needed_quantity")) and not res.get("has_quantity")
        head = ("🔎 Recherche en %d étape(s), %d source(s), en %s s.\n\n"
                % (res.get("rounds", 0), len(sources), res.get("elapsed", 0)))
        body = res["answer"]
        tail = ""
        if sources:
            tail = "\n\nSources :\n" + "\n".join(
                "• %s — %s" % (s["title"][:70], s["url"]) for s in sources[:3])
        try:
            self.kb.add_fact(topic.strip(" ?."), body[:600], source="recherche")
        except Exception:
            pass
        self._set_topic(topic)
        self.memory["last_intent"] = None
        self._save_memory()
        if manque_chiffre:
            body = ("⚠️ Je n'ai pas trouvé le chiffre exact demandé dans les pages lues.\n"
                    "Voici ce que les sources disent, sans invention de ma part :\n\n" + body)
        return {"reply": head + body + tail, "intent": "recherche_profonde",
                "confidence": res.get("score", 0.8), "source": "recherche multi-étapes",
                "sans_chiffre": manque_chiffre,
                "etapes": steps, "sources": [s["url"] for s in sources[:5]]}

    SANDBOX_STRONG_RE = re.compile(
        r"\b(?:somme|moyenne|m[ée]diane|[ée]cart[- ]type|variance|factorielle|fibonacci|"
        r"nombres? premiers?|aire|p[ée]rim[èe]tre|volume|hypot[ée]nuse|int[ée]r[eê]ts?|"
        r"pgcd|ppcm|conversion|converti[rs]?|probabilit[ée]s?|lancers?|"
        r"table de multiplication|triangle de pascal|statistiques?|"
        r"combien de (?:secondes|minutes|heures|jours|semaines|ann[ée]es|litres|grammes|"
        r"kilogrammes|kilom[èe]tres|m[èe]tres|centim[èe]tres)|"
        r"en (?:heures|minutes|secondes|jours|litres|grammes|kilogrammes|"
        r"kilom[èe]tres|centim[èe]tres|degr[ée]s))\b", re.I)

    def _wants_sandbox(self, message):
        """Vrai si la question demande un vrai calcul (au-delà de 2 + 2)."""
        m = (message or "").strip()
        if len(m) < 8 or len(m) > 500:
            return False
        if not self.SANDBOX_STRONG_RE.search(m):
            return False
        # il faut des nombres, ou un verbe de calcul explicite
        return bool(re.search(r"\d", m)) or bool(re.search(
            r"\b(?:calcule|calculer|programme|script|simule|simuler)\b", m))

    def _is_smalltalk(self, message):
        """Vrai si la phrase est une politesse / un bavardage, pas une tâche."""
        return bool(re.search(r"\b(?:bonjour|salut|bonsoir|merci|comment (?:vas|allez)[- ]tu|"
                              r"ça va|ca va|qui es[- ]tu|ton nom|blague|devinette|"
                              r"raconte[- ]moi une)\b", self._norm(message)))

    def _online_learn(self, message):
        """Question inconnue → elle cherche la réponse en ligne et la retient."""
        if len(content_tokens(message)) < 2 or online_answers.looks_like_gibberish(message):
            return None
        if online_answers.net_blocked():
            return None          # réseau en pause : on répond tout de suite, sans attendre
        try:
            res = online_answers.lookup(message)
        except Exception:
            return None
        if not res or res.get("score", 0) < 0.55:
            return None
        answer = self._clean_md(res["answer"])
        # Elle retient la réponse pour la prochaine fois (base infinie)
        try:
            self.kb.add_fact(message.strip(" ?.!…"), answer, source="cours")
        except Exception:
            pass
        self._set_topic(res.get("title") or self.kb._clean_query(message))
        self.memory["last_intent"] = None
        self._save_memory()
        suffix = f"\n\n🌐 {res['source']}"
        if res.get("url"):
            suffix += f" — {res['url']}"
        return {"reply": answer + suffix, "intent": "en_ligne",
                "confidence": 0.85, "source": res["source"],
                "url": res.get("url"), "appris": True}

    # ---------- recherche web (DuckDuckGo + Jina Reader) ----------
    # Questions d'information factuelle : jamais de réponse toute faite
    PRICE_RE = re.compile(
        r"\b(?:quel(?:le)?\s+est\s+le\s+(?:prix|cours|taux|montant|chiffre|nombre|co[ûu]t)|"
        r"quel(?:le)?\s+(?:prix|cours|taux|montant)|"
        r"combien\s+co[ûu]te|combien\s+vaut|combien\s+coute|"
        r"le\s+prix\s+(?:du|de|des|d')|la\s+cotation|le\s+cours\s+(?:du|de|des|d')|"
        r"prix\s+(?:du|de|des|d')|cours\s+(?:du|de|des|d')|"
        r"taux\s+(?:du|de|des|d')|\bcombien\s+d'?habitants|"
        r"^(?:la\s+)?population\s+(?:de|du|des|d')|"
        r"^(?:la\s+)?superficie\s+(?:de|du|des|d')|"
        r"combien\s+de\s+(?:personnes|cas|tonnes|litres|kilom)|"
        r"quelle\s+est\s+la\s+(?:population|superficie|longueur|hauteur|altitude))\b", re.I)

    DEEP_RE = re.compile(
        r"^\s*(?:(?:fais|lance|m[eè]ne)\s+(?:une\s+|des\s+)?(?:recherches?|enqu[eê]te)\s*"
        r"(?:approfondie?s?|compl[eè]te?s?|multi[\s-][eé]tapes?|pouss[eé]e?s?)?|"
        r"recherche\s+(?:approfondie|multi[\s-][eé]tapes?|compl[eè]te|pouss[eé]e)|"
        r"deep\s*research|enqu[eê]te)"
        r"\s*(?:sur|à propos de|au sujet de|concernant)?\s*[:\-]?\s*(.*)$", re.I)
    CODE_RE = re.compile(
        r"^\s*(?:[eé]cris?|code|programme|g[eé]n[eè]re|cr[eé]e)\s+(?:moi\s+)?"
        r"(?:un\s+|le\s+)?(?:petit\s+)?(?:programme|script|code(?:\s+python)?)\s*"
        r"(?:python\s*)?(?:qui|pour|afin de|servant à)?\s*(.*)$", re.I)
    PERISHABLE_RE = re.compile(
        r"\b(?:meteo|temps qu'il fait|il fait quel temps|quel temps|actualite|actu|news|"
        r"aujourd'hui|aujourd hui|demain|hier|ce soir|cette semaine|en direct|maintenant|"
        r"derniere|dernieres|dernier|score|resultat du match|cours du|cours de|prix du|"
        r"prix de|taux de change|bourse)\b")
    WEATHER_RE = re.compile(
        r"\b(?:meteo|temperature|previsions?|quel temps|il fait quel temps|temps qu'il fait|"
        r"temps fait il|il pleut|va t il pleuvoir|il va pleuvoir|pleuvra|fait il chaud|"
        r"il fait chaud|il fait froid|fait il froid|la chaleur|harmattan)\b")
    WEATHER_STRIP_RE = re.compile(
        r"(?:quelle est |c'est quoi |donne(?:[-\s]moi)? |dis(?:[-\s]moi)? |je veux |"
        r"cherche(?:\s+sur\s+le\s+web)? )?(?:la |les )?"
        r"(?:m[ée]t[ée]o|temp[ée]rature|pr[ée]visions?(?: m[ée]t[ée]o)?|quel temps fait[-\s]il|"
        r"quel temps il fait|il fait quel temps|le temps qu'il fait|temps|il pleut|"
        r"va[-\s]t[-\s]il pleuvoir|il va pleuvoir|est[-\s]ce qu'il pleut|fait[-\s]il chaud|"
        r"il fait chaud|il fait froid|fait[-\s]il froid|la chaleur|l'harmattan)|"
        r"\b(?:aujourd'hui|aujourd hui|demain|ce soir|cette nuit|maintenant|en ce moment|"
        r"actuelle?|de la semaine|cette semaine|ce matin|stp|svp|s'il te pla[iî]t|"
        r"s'il vous pla[iî]t|encore|aussi|vraiment|trop)\b|[?!.,…]", re.I)
    DEFAULT_CITY = "Korhogo"

    def _city_from(self, text):
        rest = self.WEATHER_STRIP_RE.sub(" ", text or "")
        rest = re.sub(r"^\s*(?:et\b\s*)?(?:(?:à|a|au|aux|sur|pour|en|dans|de|du|d'|chez|vers)\s+)*"
                      r"(?:(?:la|le|les|l')\s*)?", "", rest.strip(), flags=re.I)
        rest = re.sub(r"\s+", " ", rest).strip(" -'")
        if not rest or not re.search(r"[A-Za-zÀ-ÿ]{2}", rest) or len(rest.split()) > 4 \
                or self._norm(rest) in {"toi", "moi", "nous", "vous", "ici", "dehors", "chez toi",
                                        "chez moi", "chez nous", "la bas", "il", "elle", "ca",
                                        "quoi", "comment", "fait", "fait il", "et", "alors",
                                        "la", "le", "les", "a", "au", "pour", "puis"}:
            return None
        return rest

    def _weather_answer(self, text, use_context=False):
        """Météo en direct de la ville citée (Korhogo par défaut)."""
        city = self._city_from(text)
        if not city:
            ctx = self.memory.get("weather_city") if use_context else None
            city = ctx or self.DEFAULT_CITY
        found = web_search.weather(city)
        if not found:
            return None
        self.memory["weather_city"] = city
        return {"reply": f"{found['answer']}\n\n🌐 {found['title']}",
                "intent": "meteo_direct", "confidence": 0.95,
                "source": "wttr.in (météo en direct)", "url": found["url"]}

    def _web_lookup(self, topic: str, force: bool = False):
        """Cherche sur le web et met l'réponse en cache dans la base infinie."""
        self.memory["last_intent"] = None
        self._save_memory()
        # Météo : source en direct dédiée (plus fiable qu'une page de résultats)
        if self.WEATHER_RE.search(self._norm(topic)):
            w = self._weather_answer(topic)
            if w:
                return w
        # Infos périssables (météo, actualité, scores…) : jamais servies depuis le cache
        perishable = bool(self.PERISHABLE_RE.search(self._norm(topic)))
        # 1) déjà en mémoire ? (les réponses web sont cachées en base)
        hit = None if perishable else self._memory_lookup(topic, sources=("web", "apprentissage"))
        if hit:
            return {"reply": f"📚 Dans ma mémoire : {self._clean_md(hit['answer'])}",
                    "intent": "base_locale", "confidence": 1.0,
                    "source": "base locale"}
        # 2) sinon : DuckDuckGo → Jina Reader
        try:
            found = web_search.web_answer(topic)
        except Exception:
            found = None
        # Recherche automatique (non demandée) : il faut un résultat vraiment pertinent
        if found and not force and found.get("score", 1.0) < 0.6:
            found = None
        if found:
            # Cache : la prochaine fois, réponse instantanée (markdown nettoyé)
            # — seulement si la réponse est pertinente et durable
            clean = self._clean_md(found["answer"])
            if not perishable and found.get("score", 0) >= 0.5:
                self.kb.add_fact(topic, clean, source="web")
            return {
                "reply": f"{clean}\n\n🌐 {found['title']} — {found['url']}",
                "intent": "web",
                "confidence": 0.85,
                "source": "DuckDuckGo + Jina Reader",
                "url": found["url"],
            }
        if force:
            return {"reply": ("Je n'ai rien trouvé sur le web pour cette demande 😅 "
                              "Essayez de reformuler !"),
                    "intent": "web_vide", "confidence": 0.0, "source": "web"}
        return {"reply": "", "intent": None, "confidence": 0.0}

    # ---------- apprentissage en ligne ----------
    def teach(self, phrases, response):
        phrases = [p.strip() for p in (phrases or []) if p and p.strip()]
        response = (response or "").strip()
        if not phrases or not response:
            return {"ok": False, "error": "Il faut au moins une phrase ET une réponse."}

        learned = self._load_json(LEARNED_FILE, [])
        tag = "appris_" + re.sub(r"[^a-z0-9]+", "_", normalize(response))[:20].strip("_")
        existing = next((i for i in learned if i["tag"] == tag), None)
        if existing:
            existing["patterns"] = sorted(set(existing["patterns"]) | set(phrases))
        else:
            learned.append({"tag": tag, "patterns": phrases, "responses": [response]})
        self._save_json(LEARNED_FILE, learned)
        self.load_knowledge()
        acc = self.train()
        # Chaque leçon est aussi écrite dans la base infinie
        self.kb.add_fact(", ".join(phrases), response, source="apprentissage")
        return {"ok": True, "tag": tag, "added": len(phrases),
                "accuracy": round(float(acc or 0), 3),
                "total_patterns": sum(len(i["patterns"]) for i in self.intents),
                "kb_facts": self.kb.count()}

    def status(self):
        meta = self._load_json(META_FILE, {})
        return {
            "trained": self.trained,
            "intents": len(self.intents),
            "patterns": sum(len(i["patterns"]) for i in self.intents),
            "vocab": len(self.vocab),
            "accuracy": meta.get("accuracy"),
            "memory_name": self.memory.get("name"),
            "kb_facts": self.kb.count(),
            "corpus_facts": self.kb.count_by_source("corpus"),
            "cours_facts": self.kb.count_by_source("cours") + self.kb.count_by_source("auto"),
            "history": self.history_count(),
            "session_messages": len(self.session_history(100000)),
        }

    def reset_chat(self):
        """Nouvelle conversation : le contexte repart à zéro, le nom est conservé."""
        name = self.memory.get("name")
        self.memory = {"last_intent": None, "turn": self.memory.get("turn", 0)}
        if name:
            self.memory["name"] = name
        self._save_memory()
        self.clear_history()
        return {"ok": True}

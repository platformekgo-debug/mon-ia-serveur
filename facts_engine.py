# -*- coding: utf-8 -*-
"""
RÉPONSES INSTANTANÉES — capitales, monnaies, continents, villes et faits
du corpus, calculés en local (aucune requête réseau, réponse immédiate).

C'est ce que je transmets directement à l'IA : les tables de data/tables.py
et les 363 faits de corpus_seed.py, servis sans passer par le web.
"""

import os
import re
import sys

import unicodedata

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE_DIR, "data"))

try:
    from tables import PAYS, VILLES          # data/tables.py
except Exception:                             # pragma: no cover
    PAYS, VILLES = {}, {}

_INDEX = {}

# Pays de la zone franc absents de la table des monnaies
MONNAIE_EXTRA = {"Côte d'Ivoire": "franc CFA", "Guinée-Bissau": "franc CFA",
                 "Sénégal": "franc CFA", "Mali": "franc CFA", "Burkina Faso": "franc CFA",
                 "Bénin": "franc CFA", "Togo": "franc CFA", "Niger": "franc CFA"}

PLURIELS = {"États-Unis", "Pays-Bas", "Émirats arabes unis", "Comores", "Seychelles",
            "Philippines", "Maldives", "Bahamas", "Fidji", "Salomon", "Marshall",
            "Saint-Vincent-et-les-Grenadines", "Trinité-et-Tobago", "Antigua-et-Barbuda"}


MASCULINS_EN_E = {"Mexique", "Mozambique", "Zimbabwe", "Cambodge", "Belize", "Suriname",
                  "Monténégro", "Kosovo"}


def _feminin(nom):
    """La plupart des pays en -e sont féminins ; exceptions courantes listées."""
    if nom in MASCULINS_EN_E or nom in PLURIELS:
        return False
    return nom.endswith(("e", "ie", "ue", "ée", "ie")) and not nom.endswith(("a", "o", "i", "u"))


def _article(nom):
    if nom in PLURIELS:
        return "Les "
    if nom[0] in "AEIOUYÉÈÀÂÎÔÛ":
        return "L'"
    return ("La " if _feminin(nom) else "Le ")


def _pays_prep(nom):
    """« en Côte d'Ivoire », « au Ghana », « aux États-Unis », « en Iran »."""
    if nom in PLURIELS:
        return "aux " + nom
    if nom[0] in "AEIOUYÉÈÀÂÎÔÛ" or _feminin(nom):
        return "en " + nom
    return "au " + nom


def _de_avec_article(nom):
    """Forme complète : « de la Côte d'Ivoire », « de l'Autriche », « du Ghana »."""
    if nom in PLURIELS:
        return "des " + nom
    if nom.startswith(("Côte", "République")):
        return "de la " + nom
    if nom[0] in "AEIOUYÉÈÀÂÎÔÛ" or _feminin(nom):
        return "de l'" + nom if nom[0] in "AEIOUYÉÈÀÂÎÔÛ" else "de la " + nom
    return "du " + nom


def _de(nom):
    """« du Ghana », « de la Côte d'Ivoire », « des États-Unis », « d'Haïti »."""
    if nom in ("Haïti", "Honduras", "Hongrie"):
        return "d'" + nom
    if nom.startswith("Côte"):
        return "de la " + nom
    if nom.startswith("République"):
        return "de la " + nom
    if nom in PLURIELS or nom.endswith("s") and nom not in ("Koweït", "Honduras"):
        return "des " + nom
    if nom[0] in "AEIOUYÉÈÀÂÎÔÛ":
        return "d'" + nom
    return "du " + nom


def _norm(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9\s'-]", " ", t).strip()


def _build():
    if _INDEX:
        return _INDEX
    for name, (cap, mon, cont) in PAYS.items():
        _INDEX[_norm(name)] = dict(nom=name, capitale=cap,
                                   monnaie=mon or MONNAIE_EXTRA.get(name, ""),
                                   continent=cont)
    for city, country in VILLES.items():
        key = _norm(city)
        if key in _INDEX:                  # ville qui est aussi un pays (Djibouti, Koweït…)
            _INDEX[key]["ville"] = None    # ne pas répondre « Djibouti est au Djibouti »
        else:
            _INDEX[key] = dict(nom=city, ville=city, pays=country)
    return _INDEX


def _find(name):
    idx = _build()
    key = _norm(name)
    if not key:
        return None
    if key in idx:
        return idx[key]
    # tolérance : article, accents, pluriel simple
    key2 = re.sub(r"^(?:le|la|les|l|the)\s*", "", key)
    key2 = re.sub(r"^['\u2019]", "", key2)
    key2 = re.sub(r"s$", "", key2)
    for k, v in idx.items():
        k2 = re.sub(r"^(?:le|la|les|l)\s+", "", k)
        if k2 == key2 or re.sub(r"s$", "", k2) == key2:
            return v
    return None


class FactsEngine:
    """Répond en local, en une fraction de seconde."""

    CAPITALE_RE = re.compile(r"\bcapitale\b", re.I)
    MONNAIE_RE = re.compile(r"\b(?:monnaie|devise|monetaire)\b", re.I)
    CONTINENT_RE = re.compile(r"\b(?:continent|se\s+trouve[- ]t[- ]il|dans\s+quel\s+continent)\b", re.I)
    PAYS_RE = re.compile(r"\b(?:dans\s+quel\s+pays|quel\s+pays|pays\s+de|o[uù]\s+se\s+trouve|"
                         r"o[uù]\s+est\s+(?:situ[ée]e?|la\s+ville)|situ[ée]e?\s+dans)\b", re.I)
    HABITANTS_RE = re.compile(r"\b(?:combien\s+d'habitants|population|combien\s+de\s+gens)\b", re.I)

    def __init__(self):
        _build()

    # ------------------------------------------------ détection du sujet
    @staticmethod
    def _subject(question):
        q = re.sub(r"[?!.…]+$", "", (question or "").strip())
        q = re.sub(r"^(?:sur\s+quel\s+continent\s+(?:se\s+trouve(?:nt)?\s+)?|"
                   r"dans\s+quel\s+continent\s+(?:se\s+trouve(?:nt)?\s+)?|"
                   r"sur\s+quel\s+continent\s+est\s+|"
                   r"dans\s+quel\s+pays\s+(?:se\s+trouve(?:nt)?\s+|est\s+|vit\s+)?|"
                   r"quel\s+pays\s+(?:abrite\s+|a\s+pour\s+capitale\s+)?|"
                   r"o[uù]\s+se\s+trouve(?:nt)?\s+(?:la\s+ville\s+de\s+|la\s+ville\s+d'|la\s+|le\s+|l')?|"
                   r"o[uù]\s+est\s+(?:situ[ée]e?\s+)?(?:la\s+ville\s+de\s+|la\s+ville\s+d'|la\s+|le\s+|l')?)",
                   "", q, flags=re.I)
        q = re.sub(r"^(?:quelle?\s+est\s+(?:la\s+|le\s+|l')?|quels?\s+sont\s+(?:les\s+)?|"
                   r"c'?est\s+quoi\s+(?:la\s+|le\s+|l')?|quel\s+est\s+(?:la\s+|le\s+)?)",
                   "", q, flags=re.I)
        q = re.sub(r"^(?:capitale|monnaie|devise|continent|population)\s+(?:de\s+la\s+|de\s+l'|"
                   r"de\s+|du\s+|des\s+|d'|la\s+|le\s+|l')", "", q, flags=re.I)
        q = re.sub(r"^l'", "", q, flags=re.I)
        q = re.sub(r"\s+(?:est|se\s+trouve|sont)\b.*$", "", q, flags=re.I)
        q = re.sub(r"^(?:dans\s+quel\s+pays\s+se\s+trouve\s+|dans\s+quel\s+pays\s+|quel\s+pays\s+"
                   r"abrite\s+|o[uù]\s+se\s+trouve\s+(?:la\s+ville\s+de\s+)?|o[uù]\s+est\s+(?:situ[ée]e?\s+)?"
                   r"(?:la\s+ville\s+de\s+)?)", "", q, flags=re.I)
        q = re.sub(r"^(?:la\s+ville\s+de\s+|la\s+ville\s+d')", "", q, flags=re.I)
        return q.strip(" ?!.'\"«»")

    def answer(self, question):
        q = (question or "").strip()
        if not q or len(q) > 120:
            return None
        subj = self._subject(q)
        item = _find(subj) or _find(subj.split()[-1] if subj.split() else "")

        if item and "capitale" in item and self.CAPITALE_RE.search(q):
            nom, cap = item["nom"], item["capitale"]
            return {"reply": f"La capitale {_de_avec_article(nom)} est {cap}.",
                    "intent": "capitale", "confidence": 0.95, "source": "base locale"}

        if item and item.get("monnaie") and self.MONNAIE_RE.search(q):
            mon = item["monnaie"]
            # « le franc CFA », « l'euro » : « euro » se comporte comme un mot consonantique
            art = "l'" if mon[0].lower() in "aeiouy" else "le "  # « l'euro » : article « le » en français
            return {"reply": f"La monnaie {_de_avec_article(item['nom'])} est {art}{mon}.",
                    "intent": "monnaie", "confidence": 0.95, "source": "base locale"}

        if item and item.get("continent") and self.CONTINENT_RE.search(q) and "ville" not in item:
            prep = "en" if item["continent"][0] in "AEIOUÉ" else "au"
            return {"reply": f"{_article(item['nom'])}{item['nom']} se trouve {prep} "
                             f"{item['continent']}.",
                    "intent": "continent", "confidence": 0.95, "source": "base locale"}

        if item and item.get("ville") and self.PAYS_RE.search(q):
            return {"reply": f"{item['ville']} se trouve {_pays_prep(item['pays'])}.",
                    "intent": "ville_pays", "confidence": 0.95,
                    "source": "base locale"}

        if item and self.HABITANTS_RE.search(q) and item.get("nom") in PAYS:
            return None   # chiffre précis → laisser le web répondre
        return None

    def describe(self, name):
        """Fiche complète hors ligne : capitale, monnaie, continent."""
        item = _find(name)
        if not item or "capitale" not in item:
            return None
        parts = [f"📌 {item['nom']}"]
        if item.get("capitale"):
            parts.append(f"• Capitale : {item['capitale']}")
        if item.get("monnaie"):
            parts.append(f"• Monnaie : {item['monnaie']}")
        if item.get("continent"):
            parts.append(f"• Continent : {item['continent']}")
        parts.append("\n🌐 Fiche locale Mon IA")
        return "\n".join(parts)


ENGINE = FactsEngine()


if __name__ == "__main__":
    for q in sys.argv[1:] or ["Quelle est la capitale du Ghana", "quelle est la monnaie du Nigeria",
                              "sur quel continent se trouve le Japon", "dans quel pays se trouve Korhogo"]:
        print(q, "→", ENGINE.answer(q))

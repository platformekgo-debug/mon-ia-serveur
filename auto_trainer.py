# -*- coding: utf-8 -*-
"""
Auto-entraînement continu — avec les modèles GRATUITS de la clé.

Principe :
  1. une question est posée (curriculum maison, ou question sans réponse venant
     de l'utilisateur) ;
  2. un modèle gratuit y répond (Gemma, Nemotron, Ernie… :free) ;
  3. l'IA locale étudie la réponse : elle la range dans sa base de connaissances,
     l'ajoute à son corpus, et — pour les tournures de phrase — enseigne une
     nouvelle intention au réseau de neurones ;
  4. son réseau se ré-entraîne tout seul en arrière-plan.

Tout est gratuit : les modèles `:free` d'OpenRouter ne coûtent rien. Elle
n'utilise donc jamais votre crédit pour apprendre.

Contrôles :
  • budget de requêtes par heure (par défaut 40) ;
  • pause automatique si le service répond « quota atteint » ;
  • on ne redemande jamais ce qu'elle sait déjà ;
  • tout est visible dans /api/trainer (tableau de bord).
"""

import json
import os
import random
import re
import threading
import time

import llm_bridge

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
STATE_FILE = os.path.join(DATA_DIR, "autotrain.json")
CURRICULUM = os.path.join(DATA_DIR, "curriculum.txt")

# Modèles gratuits, essayés dans l'ordre (le premier qui répond gagne)
FREE_MODELS = [
    "nvidia/nemotron-3.5-lightning:free",                    # NVIDIA — rapide
    "nvidia/nemotron-3.5-super-vl:free",                     # NVIDIA — gros contexte
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",    # NVIDIA — raisonnement
    "baidu/ernie-5.5-flash-preview:free",                    # secours chinois
    "google/gemma-4-31b-it:free",                            # secours (quota souvent)
]

DEFAULTS = {
    "actif": True,
    "modele": "",              # vide = liste FREE_MODELS
    "max_par_heure": 12,       # budget de requêtes gratuites
    "intervalle": 30,          # secondes entre deux questions
    "max_sujets": 2000,
}

# Questions de départ quand le curriculum est épuisé
SEED_QUESTIONS = [
    "Qu'est-ce que l'agriculture durable ?",
    "Comment fonctionne un panneau solaire ?",
    "Quels sont les bienfaits du moringa ?",
    "Comment prévenir le paludisme ?",
    "Qu'est-ce que l'inflation ?",
    "Comment créer une petite entreprise en Côte d'Ivoire ?",
    "Qu'est-ce que l'intelligence artificielle ?",
    "Comment fonctionne une banque ?",
    "Quels sont les avantages du compost ?",
    "Comment économiser l'eau au champ ?",
    "Qu'est-ce que le changement climatique ?",
    "Comment apprendre plus vite ?",
    "Qu'est-ce que l'énergie hydraulique ?",
    "Comment soigner une plaie correctement ?",
    "Qu'est-ce qu'un microcrédit ?",
    "Pourquoi le ciel est bleu ?",
    "Comment faire du savon artisanal ?",
    "Qu'est-ce que la photosynthèse ?",
    "Comment fonctionne internet ?",
    "Quels aliments donnent de l'énergie ?",
    "Qu'est-ce que la démocratie ?",
    "Comment se protéger des arnaques en ligne ?",
    "Qu'est-ce que le recyclage ?",
    "Comment élever des poules pondeuses ?",
]


def _load():
    st = dict(DEFAULTS)
    st.update({
        "vus": [], "appris": [], "echecs": [], "deja_vus": 0,
        "requetes_heure": [], "derniere": 0.0, "quota_jusqua": 0.0,
        "demarre": time.strftime("%Y-%m-%d %H:%M:%S"),
        "modeles_ok": {}, "erreurs": 0, "actif_maintenant": False,
    })
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f) or {}
        if isinstance(saved, dict):
            st.update({k: v for k, v in saved.items() if k in st})
    except Exception:
        pass
    return st


def _save(st):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        keep = {k: st.get(k) for k in (
            "actif", "modele", "max_par_heure", "intervalle", "max_sujets",
            "vus", "appris", "echecs", "deja_vus", "requetes_heure",
            "derniere", "quota_jusqua", "demarre", "modeles_ok", "erreurs")}
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False)
    except Exception:
        pass


def _questions_curriculum():
    try:
        with open(CURRICULUM, "r", encoding="utf-8") as f:
            qs = [q.strip() for q in f if q.strip()]
    except Exception:
        qs = []
    return qs + SEED_QUESTIONS


def _deja_connu(ai, question):
    """Elle sait déjà ? Pas la peine de consommer une requête gratuite."""
    try:
        hit = ai.kb.lookup(question)
        if hit and (hit.get("answer") or "").strip():
            return True
    except Exception:
        pass
    try:
        tag, conf = ai.predict(question)
        if tag and conf >= 0.85 and not str(tag).startswith(("web", "inconnu", "en_ligne")):
            return True
    except Exception:
        pass
    return False


def _question_gratuite(question, modeles, timeout=40):
    """Interroge un modèle gratuit. Renvoie (texte, modele) ou (None, raison)."""
    cfg = llm_bridge.load_config()
    systeme = ("Tu es un professeur. Réponds en français, en 3 à 6 phrases maximum, "
               "de façon factuelle et concrète, sans introduction ni conclusion. "
               "Si tu n'es pas sûr, dis-le franchement.")
    for m in modeles:
        c = dict(cfg)
        c["model"] = m
        c["max_tokens"] = 400
        c["temperature"] = 0.4
        res = llm_bridge.chat(
            [{"role": "system", "content": systeme},
             {"role": "user", "content": question + " ?"}],
            cfg=c, timeout=timeout)
        if res.get("ok"):
            txt = (res.get("reply") or "").strip()
            if len(txt) >= 40:
                return txt, m
            continue
        err = (res.get("error") or "").lower()
        if "quota" in err or "429" in err or "trop de requêtes" in err:
            return None, "quota"
        if "modèle inconnu" in err or "404" in err:
            continue
    return None, "aucun modèle gratuit disponible"


class AutoTrainer:
    """Entraîneur de fond : gratuit, prudent, visible."""

    def __init__(self, ai):
        self.ai = ai
        self.st = _load()
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.thread = None

    # ---------- état ----------
    def snapshot(self):
        st = self.st
        recent = [{"q": a["q"], "m": a.get("m"), "t": a.get("t")}
                  for a in (st.get("appris") or [])[-12:]]
        return {
            "actif": bool(st.get("actif")),
            "en_cours": bool(st.get("actif_maintenant")),
            "modele": st.get("modele") or "gratuits (rotation)",
            "modeles_gratuits": FREE_MODELS,
            "modeles_qui_marchent": st.get("modeles_ok"),
            "appris_total": len(st.get("appris") or []),
            "deja_connus": st.get("deja_vus", 0),
            "erreurs": st.get("erreurs", 0),
            "requetes_derniere_heure": len(self._requetes_recentes()),
            "budget_par_heure": st.get("max_par_heure"),
            "intervalle_s": st.get("intervalle"),
            "quota_bloque": time.time() < (st.get("quota_jusqua") or 0),
            "prochains": [a["q"] for a in reversed(recent)],
            "derniere_activite": st.get("derniere"),
            "demarre": st.get("demarre"),
        }

    def _requetes_recentes(self):
        now = time.time()
        return [t for t in (self.st.get("requetes_heure") or []) if now - t < 3600]

    # ---------- contrôle ----------
    def configure(self, **kw):
        with self.lock:
            for k in ("actif", "modele", "max_par_heure", "intervalle"):
                if k in kw and kw[k] is not None:
                    self.st[k] = kw[k]
            _save(self.st)
        return self.snapshot()

    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop.clear()
        self.thread = threading.Thread(target=self._run, name="autotrain", daemon=True)
        self.thread.start()

    def halt(self):
        self.st["actif"] = False
        _save(self.st)
        self.stop.set()

    # ---------- boucle ----------
    def _run(self):
        while not self.stop.is_set():
            try:
                self._step()
            except Exception as e:                      # jamais de crash de fond
                self.st["erreurs"] = self.st.get("erreurs", 0) + 1
                print(f"[auto-gratuit] erreur : {type(e).__name__}: {e}")
            pause = max(5, int(self.st.get("intervalle") or 20))
            for _ in range(pause):
                if self.stop.is_set():
                    return
                time.sleep(1)

    def _step(self):
        if not self.st.get("actif"):
            self.st["actif_maintenant"] = False
            return
        if time.time() < (self.st.get("quota_jusqua") or 0):
            self.st["actif_maintenant"] = False
            return
        if len(self._requetes_recentes()) >= int(self.st.get("max_par_heure") or 40):
            self.st["actif_maintenant"] = False
            return

        self.st["actif_maintenant"] = True
        question = self._choisir_question()
        if not question:
            self.st["actif_maintenant"] = False
            return

        modeles = [self.st["modele"]] if self.st.get("modele") else FREE_MODELS
        texte, info = _question_gratuite(question, modeles)
        self.st["requetes_heure"] = self._requetes_recentes() + [time.time()]
        self.st["derniere"] = time.strftime("%Y-%m-%d %H:%M:%S")

        if not texte:
            if info == "quota":
                self.st["quota_jusqua"] = time.time() + 900      # 15 min de pause
                print("[auto-gratuit] quota atteint → pause de 15 minutes")
            self.st["erreurs"] = self.st.get("erreurs", 0) + 1
            _save(self.st)
            return

        self.st.setdefault("modeles_ok", {})[info] = \
            self.st.get("modeles_ok", {}).get(info, 0) + 1

        # --- apprentissage ---
        appris = self._apprendre(question, texte)
        if appris:
            self.st.setdefault("appris", []).append(
                {"q": question, "m": info, "t": time.strftime("%H:%M")})
            self.st["appris"] = self.st["appris"][-500:]
        _save(self.st)

    def _choisir_question(self):
        vus = set(self.st.get("vus") or [])
        pool = _questions_curriculum()
        random.shuffle(pool)
        for q in pool:
            if q in vus:
                continue
            if _deja_connu(self.ai, q):
                vus.add(q)
                self.st["deja_vus"] = self.st.get("deja_vus", 0) + 1
                continue
            vus.add(q)
            self.st["vus"] = list(vus)[-6000:]
            return q
        # curriculum épuisé : questions suggérées par les manques de l'utilisateur
        for q in (self.st.get("manques") or [])[:50]:
            if q not in vus:
                vus.add(q)
                self.st["vus"] = list(vus)[-6000:]
                return q
        return None

    def _apprendre(self, question, texte):
        """Range la réponse dans la base, le corpus, et enseigne une intention."""
        texte = re.sub(r"\s+", " ", texte).strip()
        if len(texte) < 40:
            return False
        sujet = question.strip(" ?.!…")
        ok = False
        try:
            self.ai.kb.add_fact(sujet, texte, source="auto-gratuit")
            ok = True
        except Exception:
            pass
        try:
            with open(os.path.join(DATA_DIR, "corpus_auto.txt"), "a", encoding="utf-8") as f:
                f.write(f"{sujet} => {texte}\n")
        except Exception:
            pass
        # l'utilisateur a posé la question : elle mérite aussi une intention
        try:
            tag = "auto_" + re.sub(r"[^a-z0-9]+", "_", sujet.lower())[:28].strip("_")
            if tag not in ("auto_",) and not any(
                    i.get("tag") == tag for i in getattr(self.ai, "intents", [])):
                self.ai.teach([question], texte[:220])
                self.ai.train(epochs=600, lr=0.01)   # ré-entraînement de fond
        except Exception as e:
            print(f"[auto-gratuit] entraînement réseau ignoré : {type(e).__name__}")
        return ok

    def signaler_manque(self, question):
        """L'utilisateur a posé une question restée sans réponse : on l'ajoute."""
        manques = self.st.setdefault("manques", [])
        if question and question not in manques:
            manques.insert(0, question)
            del manques[200:]
            _save(self.st)

# -*- coding: utf-8 -*-
"""
ENTRAÎNEUR AUTOMATIQUE — l'IA s'entraîne toute seule, en ligne, sans fin.

Trois activités tournent en boucle tant que le serveur est allumé :
  1. PROGRAMME   : elle étudie les questions du programme (data/curriculum.txt),
                   va chercher la réponse en ligne et la mémorise.
  2. EXPLORATION : elle tire un article au hasard sur Wikipédia et en retient
                   le résumé → connaissance neuve à chaque passage, à l'infini.
  3. RÉSEAU      : toutes les 15 nouvelles connaissances, elle les intègre à son
                   réseau de neurones et se réentraîne (précision mesurée).

Tout est visible dans data/selftrain.json (et /api/selftrain).
Lancer à la main :  python3 self_trainer.py --once 30   (étudie 30 questions)
                    python3 self_trainer.py --forever
"""

import json
import os
import random
import re
import threading
import time

import online_answers
import facts_engine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CURRICULUM = os.path.join(DATA_DIR, "curriculum.txt")
PROGRESS = os.path.join(DATA_DIR, "selftrain.json")
LEARNED_FILE = os.path.join(DATA_DIR, "learned.json")
META_FILE = os.path.join(DATA_DIR, "model_meta.json")

MAX_AUTO_INTENTS = 120      # connaissances intégrées au réseau de neurones
BATCH_FOR_NET = 15          # réentraînement tous les 15 acquis
THROTTLE = 3.0              # secondes entre deux requêtes (politesse réseau)


class SelfTrainer:
    def __init__(self, ai, throttle=THROTTLE, forever=True):
        self.ai = ai
        self.throttle = throttle
        self.pause = 0          # secondes d'attente courantes (s'allonge si ça bloque)
        self.forever = forever
        self.lock = threading.Lock()
        self.stop_flag = threading.Event()
        self.thread = None
        progress = self._load_progress()
        self.stats = progress

    # ------------------------------------------------ état
    def _load_progress(self):
        try:
            with open(PROGRESS, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            d = {}
        d.setdefault("learned", 0)
        d.setdefault("studied", [])
        d.setdefault("explored", 0)
        d.setdefault("retrained", 0)
        d.setdefault("errors", 0)
        d.setdefault("last_question", "")
        d.setdefault("last_source", "")
        d.setdefault("started", None)
        return d

    def _save(self):
        try:
            with open(PROGRESS, "w", encoding="utf-8") as f:
                json.dump(self.stats, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def snapshot(self):
        s = dict(self.stats)
        s["running"] = bool(self.thread and self.thread.is_alive())
        s["queue_left"] = max(0, len(self._curriculum()) - len(set(s.get("studied", []))))
        return s

    # ------------------------------------------------ savoir-faire
    def _curriculum(self):
        try:
            with open(CURRICULUM, encoding="utf-8") as f:
                return [l.strip() for l in f
                        if l.strip() and not l.startswith("#")]
        except FileNotFoundError:
            return []

    # Mots qui trahissent une réponse hors sujet (autre sens du mot, page de commune…)
    HORS_SUJET = ("commune", "département", "patronyme", "homonymie", "film de", "album de",
                  "série télévisée", "chanson de", "groupe de musique", "roman de",
                  "station", "navire", "club de football")

    def _quality(self, question, answer):
        """Contrôle qualité avant de mémoriser : la réponse doit vraiment parler du sujet."""
        import re
        from knowledge_base import content_tokens
        low = answer.lower()
        keys = [k for k in online_answers.KNOWN_KEYWORDS
                if re.search(r"\b" + re.escape(k) + r"\b", question.lower())]
        if keys and not any(k in low for k in keys[:3]):
            return False                       # « qui a inventé X » sans le mot-clé
        q_toks = [t for t in content_tokens(question) if len(t) >= 5]
        if q_toks and not any(t in low for t in q_toks):
            return False                       # la réponse ne reprend pas le sujet
        if any(h in low[:90] for h in self.HORS_SUJET):
            return False
        return True

    def _remember(self, question, answer, source):
        """Enregistre la connaissance (base infinie + historique d'apprentissage)."""
        answer = online_answers._strip_html(answer).strip()
        if len(answer) < 40:
            return False
        if len(answer) > 380:
            cut = answer[:380]
            dot = cut.rfind(". ")
            answer = cut[:dot + 1] if dot > 120 else cut.rstrip() + "…"
        if not self._quality(question, answer):
            return False
        added = self.ai.kb.add_fact(question, answer, source=source)
        if not added:
            return False
        with self.lock:
            self.stats["learned"] += 1
            self.stats["last_question"] = question
            self.stats["last_source"] = source
        # Intégration périodique au réseau de neurones
        if self.stats["learned"] % BATCH_FOR_NET == 0:
            self._integrate_to_net()
        self._save()
        return True

    def study_one(self, question):
        question = (question or "").strip()
        if not question or online_answers.looks_like_gibberish(question):
            return None
        # Déjà répondable en local (tables transmises, corpus, base) → rien à faire
        if facts_engine.ENGINE.answer(question) or self.ai._memory_lookup(question):
            self.stats["studied"].append(question)
            self._save()
            return "déjà su"
        res = online_answers.lookup(question)
        if not res or res.get("score", 0) < 0.55:
            self.stats["errors"] += 1
            # on ralentit un peu plus à chaque échec consécutif (max 15 s)
            self.pause = min(15.0, (self.pause or 0) + 1.0)
            time.sleep(self.throttle + self.pause)
            self._save()
            return None
        self.pause = 0
        time.sleep(self.throttle)
        self._remember(question, res["answer"], source="cours")
        self.stats["studied"].append(question)
        self._save()
        return res["answer"]

    def explore_once(self):
        """Article Wikipédia au hasard → connaissance neuve, indéfiniment."""
        if online_answers.net_blocked():
            return None
        url = ("https://fr.wikipedia.org/w/api.php?action=query&format=json"
               "&list=random&rnlimit=1&rnnamespace=0")
        data = online_answers._http_json(url, timeout=8)
        pages = ((data or {}).get("query") or {}).get("random") or []
        if not pages:
            return None
        title = pages[0]["title"]
        known = self.ai.kb._memory_lookup(title, sources=None)
        if known:
            return None
        res = online_answers._wiki_summary(title)
        if not res:
            return None
        question = f"qu'est-ce que {title}"
        if self._remember(question, res["answer"], source="auto"):
            self.stats["explored"] = self.stats.get("explored", 0) + 1
            self._save()
            return question
        return None

    def _integrate_to_net(self):
        """Ajoute les dernières connaissances au réseau de neurones et le réentraîne."""
        try:
            facts = [f for f in self.ai.kb.recent(400) if f["source"] in ("cours", "auto")]
        except Exception:
            return
        if not facts:
            return
        learned = self.ai._load_json(LEARNED_FILE, [])
        existing = {" ".join(i["patterns"]).lower() for i in learned}
        autos = [i for i in learned if i["tag"].startswith("auto_")]
        room = MAX_AUTO_INTENTS - len(autos)
        new = []
        for f in facts:
            if room <= 0:
                break
            if f["question"].lower() in existing:
                continue
            answer = f["answer"]
            # Une réponse courte et nette : une intention ne doit pas débiter un roman
            if len(answer) > 320:
                cut = answer[:320]
                dot = cut.rfind(". ")
                answer = cut[:dot + 1] if dot > 120 else cut.rstrip() + "…"
            new.append({"tag": "auto_" + str(f["id"]),
                        "patterns": [f["question"]],
                        "responses": [answer]})
            existing.add(f["question"].lower())
            room -= 1
        if not new:
            return
        learned.extend(new)
        self.ai._save_json(LEARNED_FILE, learned)
        self.ai.load_knowledge()
        acc = self.ai.train(epochs=700)
        self.stats["retrained"] = self.stats.get("retrained", 0) + 1
        self.stats["accuracy"] = round(float(acc or 0), 4)
        self.stats["intents"] = len(self.ai.intents)
        self.stats["patterns"] = sum(len(i["patterns"]) for i in self.ai.intents)
        self.stats["vocab"] = len(self.ai.vocab)
        self._save()

    # ------------------------------------------------ boucle
    def run_once(self, limit=20):
        done = 0
        studied = set(self.stats.get("studied", []))
        for q in self._curriculum():
            if self.stop_flag.is_set() or done >= limit:
                break
            if q in studied:
                continue
            out = self.study_one(q)
            done += 1
            if out:
                print(f"[auto] {q[:60]} → su")
        self._save()
        return done

    def run(self, limit=None):
        self.stats["started"] = self.stats.get("started") or time.strftime("%Y-%m-%d %H:%M:%S")
        round_no = 0
        while not self.stop_flag.is_set() and (limit is None or round_no < limit):
            round_no += 1
            # Réseau en difficulté : on patiente au lieu d'insister
            if online_answers.net_blocked():
                waited = 0
                while online_answers.net_blocked() and not self.stop_flag.is_set() and waited < 60:
                    time.sleep(2)
                    waited += 2
                continue
            studied = set(self.stats.get("studied", []))
            queue = [q for q in self._curriculum() if q not in studied]
            if queue:
                q = random.choice(queue[:40])
                try:
                    out = self.study_one(q)
                    if out:
                        if self.stats["learned"] % 10 == 1:
                            print(f"[auto] étude en cours — {len(self.stats['studied'])} questions "
                                  f"vues, {self.stats['learned']} connaissances retenues")
                except Exception as e:
                    self.stats["errors"] += 1
                    print(f"[auto] erreur étude : {type(e).__name__}")
                continue
            # Programme terminé → exploration libre, sans fin
            try:
                t = self.explore_once()
                if t:
                    print(f"[auto] découvert : {t[:70]}")
            except Exception as e:
                self.stats["errors"] += 1
                print(f"[auto] erreur exploration : {type(e).__name__}")
            time.sleep(self.throttle)
            if not self.forever:
                break
        return self.stats

    def start_background(self):
        if self.thread and self.thread.is_alive():
            return self.thread
        self.thread = threading.Thread(target=self.run, name="selftrain", daemon=True)
        self.thread.start()
        return self.thread

    def stop(self):
        self.stop_flag.set()


if __name__ == "__main__":
    import sys
    from ai_engine import ChatAI

    ai = ChatAI()
    ai.ensure_trained()
    t = SelfTrainer(ai)
    if "--once" in sys.argv:
        n = int(sys.argv[sys.argv.index("--once") + 1]) if len(sys.argv) > 2 else 20
        print(f"Étude de {n} questions…")
        t.run(limit=n)
        print(json.dumps(t.snapshot(), ensure_ascii=False, indent=1))
    else:
        print("Entraînement continu (Ctrl+C pour arrêter)…")
        try:
            t.run()
        except KeyboardInterrupt:
            print(json.dumps(t.snapshot(), ensure_ascii=False, indent=1))

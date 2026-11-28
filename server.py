# -*- coding: utf-8 -*-
"""Serveur web de l'IA — sert l'interface et l'API de conversation."""

import json
import os
import time
import threading
import urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

import auto_trainer
import sauvegarde_github

# sur un hébergement gratuit, le disque est vidé à chaque redémarrage :
# on récupère la mémoire apprise avant de charger le moteur
sauvegarde_github.restaurer()
import deep_research
import llm_bridge
import python_sandbox
import web_search
from ai_engine import ChatAI

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
# Code d'accès facultatif : si MON_IA_CODE est défini, l'application le demande
# avant d'afficher quoi que ce soit (utile quand on ouvre l'IA sur internet).
ACCESS_CODE = os.environ.get("MON_IA_CODE", "").strip()
VERSION = "3.0"
BUILD = "2026-11-27"
HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", 8765))

ai = ChatAI()
trained_acc = ai.ensure_trained()

# ---------- entraînement automatique en continu (désactivable) ----------
trainer = None
if os.environ.get("MON_IA_AUTO", "1") == "1":
    try:
        from self_trainer import SelfTrainer
        trainer = SelfTrainer(ai)
        trainer.start_background()
    except Exception as e:          # l'IA doit rester disponible même sans ça
        print(f"[auto] entraîneur indisponible : {type(e).__name__}: {e}")
print(f"[IA] Modèle chargé — {ai.status()} (traînage initial: {trained_acc})")

# ---------- auto-entraînement gratuit (modèles :free), en arrière-plan ----------
autotrain = None
if os.environ.get("MON_IA_AUTOTRAIN", "1") == "1":
    try:
        autotrain = auto_trainer.AutoTrainer(ai)
        if autotrain.snapshot()["actif"]:
            autotrain.start()
        print(f"[auto-gratuit] entraînement continu : "
              f"{'actif' if autotrain.snapshot()['en_cours'] else 'en veille'} "
              f"({autotrain.snapshot()['appris_total']} acquis)")
    except Exception as e:
        print(f"[auto-gratuit] indisponible : {type(e).__name__}: {e}")

# ---------- sauvegarde de la mémoire sur GitHub ----------
try:
    sauvegarde_github.demarrer()
except Exception as e:
    print(f"[sauvegarde] indisponible : {type(e).__name__}: {e}")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        # Le navigateur ne doit JAMAIS garder une ancienne version de la page
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.send_header("X-Mon-IA-Version", f"{VERSION} ({BUILD})")
        super().end_headers()

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return {}

    def _page(self, titre, corps, code=200):
        html = ("<!doctype html><html lang=\"fr\"><meta charset=\"utf-8\">"
                "<title>" + titre + "</title>"
                "<body style=\"font-family:system-ui,sans-serif;background:#15161a;color:#e8e8ea;"
                "padding:40px;line-height:1.65\"><h1 style=\"font-size:20px\">" + titre +
                "</h1>" + corps + "</body></html>")
        body = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_error(self, code, message=None, explain=None):
        """Toute page inconnue mène au chat, avec la version en clair."""
        if code != 404:
            return super().send_error(code, message, explain)
        self._page("Page inconnue — Mon IA",
                   "<p>Cette adresse n'existe pas sur ce serveur.</p>"
                   "<p>Version du serveur : <b>" + VERSION + " (" + BUILD + ")</b></p>"
                   "<p>Si vous attendiez la version 3.0 et que ce numéro est plus ancien, "
                   "vous parlez encore à un ancien serveur : fermez toutes les fenêtres "
                   "noires et relancez <code>DEMARRER.bat</code>.</p>"
                   "<p><a style=\"color:#6cc7ff\" href=\"/\">→ Aller au chat</a></p>",
                   404)

    # ---------- code d'accès (facultatif) ----------
    def _cookie_ok(self):
        """Le visiteur a-t-il déjà le bon cookie ?"""
        if not ACCESS_CODE:
            return True
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "monia_code" and v.strip() == ACCESS_CODE:
                return True
        return False

    def _url_code(self, parsed):
        qs = urllib.parse.parse_qs(parsed.query)
        return (qs.get("c") or qs.get("code") or [""])[0].strip()

    def _code_ok(self, parsed):
        """Accès autorisé : cookie valide ou code correct dans l'URL."""
        if not ACCESS_CODE:
            return True
        return self._cookie_ok() or self._url_code(parsed) == ACCESS_CODE

    def _ask_code(self, parsed):
        self._page("Code d'accès — Mon IA",
                   "<p>Cette IA est protégée par un code.</p>"
                   "<form method=\"get\" action=\"/\">"
                   "<input name=\"c\" placeholder=\"Code d'accès\" autofocus "
                   "style=\"padding:11px;border-radius:10px;border:1px solid #444;"
                   "background:#1e1f24;color:#e8e8ea;width:220px\"> "
                   "<button style=\"padding:11px 18px;border-radius:10px;border:0;"
                   "background:#2f6df6;color:#fff;cursor:pointer\">Entrer</button></form>"
                   "<p style=\"opacity:.6;font-size:13px\">Le code est affiché dans "
                   "PARTAGER.bat, sur l'ordinateur qui héberge l'IA.</p>",
                   401)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        # le code est demandé pour tout, sauf le ping (utile aux outils)
        if ACCESS_CODE and path != "/api/ping":
            if self._url_code(parsed) == ACCESS_CODE and not self._cookie_ok():
                # lien ?c=CODE : on pose le cookie puis on nettoie l'URL
                self.send_response(302)
                self.send_header("Set-Cookie",
                                 f"monia_code={ACCESS_CODE}; Path=/; Max-Age=2592000; SameSite=Lax")
                self.send_header("Location", path or "/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if not self._cookie_ok():
                return self._ask_code(parsed)
        if path == "/api/gratuit":
            import llm_bridge as _lb
            epuise = None
            try:
                epuise = _lb.modele_gratuit_disponible() is False
            except Exception:
                epuise = None
            return self._json({
                "modele": os.environ.get("MON_IA_MODELE_GRATUIT",
                                         "nvidia/nemotron-3.5-lightning:free"),
                "quota_epuise": epuise,
                "gemini_disponible": bool(os.environ.get("MON_IA_GEMINI_KEY")),
                "conseil": ("Le quota quotidien des modèles gratuits est épuisé. "
                            "Deux solutions : attendre demain, ou ajouter 10 $ de crédit "
                            "pour 1000 requêtes gratuites par jour, ou mettre une clé "
                            "Google AI Studio."),
            })
        if path == "/api/sauvegarde":
            etat = dict(sauvegarde_github.ETAT)
            etat["configuree"] = sauvegarde_github.actif()
            etat["depot"] = os.environ.get("MON_IA_GH_REPO", "")
            return self._json(etat)
        if path == "/api/ping":
            return self._json({"ok": True, "ts": time.time(),
                               "version": VERSION, "build": BUILD,
                               "protege": bool(ACCESS_CODE)})
        if path == "/api/version":
            return self._json({"version": VERSION, "build": BUILD,
                               "outils": ["bac_a_sable_python", "recherche_multi_etapes",
                                          "duckduckgo", "grand_modele"]})
        if path == "/api/chat":
            # Repli quand le POST est bloqué par le proxy : /api/chat?m=bonjour
            qs = urllib.parse.parse_qs(parsed.query)
            msg = (qs.get("m") or qs.get("message") or [""])[0]
            if msg.strip():
                return self._json(ai.respond(msg))
        if path == "/api/status":
            st = ai.status()
            st["version"] = VERSION
            st["build"] = BUILD
            try:
                st["web"] = web_search.search_status()
                st["outils"] = {"bac_a_sable_python": True, "recherche_multi_etapes": True}
            except Exception:
                pass
            return self._json(st)
        if path == "/api/history":
            # Conversation en cours (réaffichée quand on recharge la page)
            rows = ai.session_history(200)
            return self._json({"messages": [{"role": r, "text": t, "intent": i}
                                            for r, t, i in rows]})
        if path == "/api/selftrain":
            return self._json(trainer.snapshot() if trainer else {"running": False})
        if path == "/api/research":
            # Recherche multi-étapes lancée en arrière-plan : on peut suivre les étapes
            qs = urllib.parse.parse_qs(parsed.query)
            q = (qs.get("q") or qs.get("m") or [""])[0].strip()
            if not q:
                return self._json({"error": "question manquante"}, 400)
            if (qs.get("start") or ["0"])[0] == "1":
                deep_research.start_job(q)
            job = deep_research.get_job(q)
            if not job:
                return self._json({"error": "recherche introuvable"}, 404)
            return self._json(job.snapshot())
        if path == "/api/sandbox":
            # Bac à sable Python : /api/sandbox?code=... (ou ?q=question)
            qs = urllib.parse.parse_qs(parsed.query)
            code = (qs.get("code") or [""])[0]
            q = (qs.get("q") or [""])[0].strip()
            if code:
                return self._json(python_sandbox.run(code, timeout=8.0))
            if q:
                import code_writer
                return self._json(code_writer.answer_with_code(q, timeout=8.0))
            return self._json({"error": "code ou q manquant"}, 400)
        if path == "/api/trainer":
            if not autotrain:
                return self._json({"actif": False, "raison": "désactivé"})
            return self._json(autotrain.snapshot())
        if path == "/api/llm":
            # État du grand modèle + liste des fournisseurs possibles
            return self._json({"status": llm_bridge.status(),
                               "fournisseurs": {k: {"label": v["label"], "modele": v["model"],
                                                    "cle": v["needs_key"], "note": v["note"],
                                                    "url_cle": v.get("url_cle", "")}
                                                for k, v in llm_bridge.PROVIDERS.items()}})
        if path in ("/version", "/api/v"):
            return self._json({"version": VERSION, "build": BUILD})
        if path == "/api/knowledge":
            return self._json({"count": ai.kb.count(),
                               "facts": ai.kb.recent(100)})
        if path in ("/", "/index.html"):
            # page d'accueil : version affichée dans le source, vérifiable en 2 s
            try:
                with open(os.path.join(STATIC_DIR, "index.html"), "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Mon-IA-Version", f"{VERSION} ({BUILD})")
                self.end_headers()
                self.wfile.write(body)
                return
            except Exception:
                pass
        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if not self._code_ok(parsed):
            return self._ask_code(parsed)
        data = self._read_json()
        if path == "/api/chat":
            result = ai.respond(str(data.get("message", "")))
            return self._json(result)
        if path == "/api/trainer":
            if not autotrain:
                return self._json({"ok": False, "raison": "désactivé"}, 503)
            if data.get("arreter"):
                autotrain.halt()
                return self._json({"ok": True, "etat": autotrain.snapshot()})
            if data.get("demarrer"):
                autotrain.configure(actif=True)
                autotrain.start()
                return self._json({"ok": True, "etat": autotrain.snapshot()})
            etat = autotrain.configure(
                actif=data.get("actif"),
                modele=data.get("modele"),
                max_par_heure=data.get("max_par_heure"),
                intervalle=data.get("intervalle"))
            if data.get("actif") and not autotrain.snapshot()["en_cours"]:
                autotrain.start()
            return self._json({"ok": True, "etat": etat})
        if path == "/api/llm":
            # Enregistrer la configuration du grand modèle
            cfg = llm_bridge.load_config()
            for k in ("enabled", "provider", "api_key", "model", "base_url",
                      "temperature", "max_tokens", "timeout", "personnalite"):
                if k in data:
                    cfg[k] = data[k]
            if data.get("tester"):
                res = llm_bridge.test(cfg)
                llm_bridge.save_config(cfg)
                return self._json({"saved": True, "test": res,
                                   "status": llm_bridge.status(cfg)})
            ok = llm_bridge.save_config(cfg)
            return self._json({"saved": ok, "status": llm_bridge.status(cfg)})
        if path == "/api/teach":
            phrases = data.get("phrases") or []
            if isinstance(phrases, str):
                phrases = [p for p in phrases.replace("\n", ",").split(",") if p.strip()]
            return self._json(ai.teach(phrases, str(data.get("response", ""))))
        if path == "/api/reset":
            return self._json(ai.reset_chat())
        if path == "/api/knowledge":
            question = str(data.get("question", "")).strip()
            answer = str(data.get("answer", "")).strip() or question
            ok = ai.kb.add_fact(question, answer, source="manuel")
            return self._json({"ok": ok, "count": ai.kb.count()})
        if path.startswith("/api/knowledge/delete"):
            fid = int(data.get("id", 0))
            ok = ai.kb.delete(fid)
            return self._json({"ok": ok, "count": ai.kb.count()})
        return self._json({"error": "inconnu"}, 404)

    def handle_one_request(self):
        """Une requête qui plante ne doit jamais tuer le serveur."""
        try:
            super().handle_one_request()
        except BrokenPipeError:
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            try:
                self._json({"reply": "Petit souci de mon côté, renvoyez votre message 🙂",
                            "intent": "erreur", "confidence": 0.0}, 200)
            except Exception:
                pass

    def log_message(self, fmt, *args):
        pass          # journal silencieux : moins d'écritures, serveur plus stable


def _lan_ip():
    """Adresse IP locale, pour ouvrir l'IA depuis un téléphone."""
    import socket
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return None


def _open_browser():
    import webbrowser
    try:
        webbrowser.open(f"http://localhost:{PORT}")
    except Exception:
        pass


def main():
    import traceback
    while True:
        try:
            server = ThreadingHTTPServer((HOST, PORT), Handler)
            server.daemon_threads = True
            print(f"[IA] Serveur démarré (écoute sur {HOST}:{PORT})")
            print("")
            print("     ================================================")
            print(f"       OU V R E Z   :   http://localhost:{PORT}")
            print("     ================================================")
            print("")
            lan = _lan_ip()
            if lan:
                print(f"     Depuis un téléphone (même Wi-Fi) : http://{lan}:{PORT}")
            print("     N'utilisez PAS http://0.0.0.0 : c'est l'adresse d'écoute,")
            print("     pas une adresse de navigateur.")
            print("     Pour arrêter : Ctrl+C")
            print("")
            if os.environ.get("MON_IA_NOBROWSER") != "1":
                threading.Timer(1.5, _open_browser).start()
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n[IA] arrêt demandé — au revoir !")
            return
        except OSError as e:
            print(f"[IA] Le port {PORT} est déjà utilisé ({e}).")
            print("     Fermez l'autre fenêtre de Mon IA, ou changez PORT dans server.py.")
            return
        except Exception:
            traceback.print_exc()
            print("[IA] redémarrage du serveur dans 1 s…")
            time.sleep(1)


if __name__ == "__main__":
    main()

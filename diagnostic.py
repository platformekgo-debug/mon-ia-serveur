# -*- coding: utf-8 -*-
"""Diagnostic : quelles versions de l'IA sont installées, quel serveur écoute ?"""
import json, os, socket, sys, urllib.request

ICI = os.path.dirname(os.path.abspath(__file__))

def cle(path, nom):
    try:
        s = open(os.path.join(path, nom), encoding="utf-8").read()
    except Exception:
        return "absent"
    if "VERSION = \"3.0\"" in s:
        return "VERSION 3.0 (à jour)"
    if "api/version" in s:
        return "version 2 (ancienne)"
    return "version 1 (très ancienne)"

def interroge(port):
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/api/ping", timeout=3) as r:
            d = json.loads(r.read().decode())
        return d
    except Exception as e:
        return {"erreur": type(e).__name__}

def port_libre(port):
    s = socket.socket()
    s.settimeout(2)
    try:
        s.connect(("127.0.0.1", port))
        return False
    except Exception:
        return True
    finally:
        s.close()

print("=" * 62)
print(" DIAGNOSTIC MON IA")
print("=" * 62)
print(f"Dossier du diagnostic : {ICI}")
print(f"Server.py ici         : {cle(ICI, 'server.py')}")
print(f"Python                : {sys.version.split()[0]}")
try:
    import numpy  # noqa: F401
    _numpy = "oui"
except Exception:
    _numpy = "NON — à installer"
print(f"numpy                 : {_numpy}")

# configuration du grand modèle
try:
    cfg = json.load(open(os.path.join(ICI, "data", "llm.json"), encoding="utf-8"))
    etat = "activé" if cfg.get("enabled") else "désactivé (mode local)"
    print(f"Cerveau               : {cfg.get('provider')} — {etat} — clé "
          f"{'présente' if cfg.get('api_key') else 'absente'}")
except Exception:
    print("Cerveau               : aucun réglage enregistré (mode local)")

print("-" * 62)
print(" Port 8765 :", "libre — aucun serveur ne tourne" if port_libre(8765)
      else "occupé par un serveur")
r = interroge(8765)
if "erreur" in r:
    print(f" Réponse               : aucune ({r['erreur']})")
else:
    print(f" Réponse               : serveur actif, version {r.get('version', 'INCONNUE (ancienne version)')}")
    print(f" Build                 : {r.get('build', '—')}")

print("-" * 62)
autres = []
dossier = os.path.dirname(ICI)
try:
    for nom in sorted(os.listdir(dossier)):
        p = os.path.join(dossier, nom)
        if os.path.isdir(p) and os.path.isfile(os.path.join(p, "server.py")):
            v = cle(p, "server.py")
            if v != "absent":
                autres.append((nom, v))
except Exception:
    pass
if autres:
    print(" Autres copies trouvées :")
    for nom, v in autres:
        print(f"   • {nom:28s} {v}")
else:
    print(" Autres copies          : aucune")

print("=" * 62)
print(" Que faire :")
print("  1. Fermez TOUTES les fenêtres noires (Ctrl+C).")
print("  2. Lancez DEMARRER.bat depuis le dossier indiqué ci-dessus.")
print("  3. Ouvrez http://localhost:8765  puis  Ctrl + F5")
print("=" * 62)

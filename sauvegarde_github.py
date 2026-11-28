"""
Sauvegarde de la mémoire de l'IA sur GitHub.

Sur un hébergement gratuit (Render), le disque est effacé à chaque redémarrage :
l'IA oublierait tout ce qu'elle a appris. Ce module range sa mémoire dans un
dépôt GitHub privé et la récupère au démarrage.

Réglages (variables d'environnement) :
    MON_IA_GH_TOKEN   jeton GitHub (droits "Contents: Read and write")
    MON_IA_GH_REPO    "utilisateur/depot"
    MON_IA_GH_CHEMIN  dossier dans le dépôt (défaut : sauvegarde)

Rien n'est obligatoire : sans ces variables, le module ne fait rien.
"""
import base64
import io
import json
import os
import threading
import time
import urllib.error
import urllib.request
import zipfile

RACINE = os.path.dirname(os.path.abspath(__file__))
DONNEES = os.path.join(RACINE, "data")

# fichiers qui constituent la mémoire vivante
IMPORTANTS = [
    ("data/knowledge.db", "knowledge.db"),
    ("data/intents.json", "intents.json"),
    ("data/learned.json", "learned.json"),
    ("data/memory.json", "memory.json"),
    ("data/corpus_auto.txt", "corpus_auto.txt"),
    ("data/autotrain.json", "autotrain.json"),
]


ETAT = {"actif": False, "restaures": 0, "derniere_sauvegarde": "", "erreur": "",
        "derniere_restauration": ""}


def _cfg():
    return {
        "token": os.environ.get("MON_IA_GH_TOKEN", "").strip(),
        "repo": os.environ.get("MON_IA_GH_REPO", "").strip(),
        "chemin": os.environ.get("MON_IA_GH_CHEMIN", "sauvegarde").strip("/"),
    }


def actif():
    c = _cfg()
    return bool(c["token"] and c["repo"])


def _api(cfg, methode="GET", corps=None):
    url = ("https://api.github.com/repos/%s/contents/%s/mon-ia-data.zip"
           % (cfg["repo"], cfg["chemin"]))
    donnees = json.dumps(corps).encode() if corps is not None else None
    req = urllib.request.Request(url, data=donnees, method=methode, headers={
        "Authorization": "Bearer " + cfg["token"],
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "MonIA-Sauvegarde",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise


def _sha_actuel(cfg):
    return (_api(cfg) or {}).get("sha", "")


def sauvegarder(force=False):
    """Range la mémoire dans le dépôt GitHub. Renvoie True si réussi."""
    if not actif():
        return False
    cfg = _cfg()
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for source, nom in IMPORTANTS:
            chemin = os.path.join(RACINE, source)
            if os.path.exists(chemin):
                z.write(chemin, nom)
    contenu = base64.b64encode(tampon.getvalue()).decode()
    corps = {
        "message": "mémoire de l'IA — " + time.strftime("%Y-%m-%d %H:%M"),
        "content": contenu,
    }
    sha = _sha_actuel(cfg)
    if sha:
        corps["sha"] = sha
    try:
        _api(cfg, "PUT", corps)
        ETAT["derniere_sauvegarde"] = time.strftime("%Y-%m-%d %H:%M:%S")
        ETAT["erreur"] = ""
        print("[sauvegarde] mémoire envoyée sur GitHub (%d Ko)" % (len(contenu) // 1400))
        return True
    except Exception as e:
        print("[sauvegarde] échec :", e)
        return False


def _compter_faits(blob):
    """Nombre de faits dans une base sqlite en mémoire."""
    import sqlite3
    import tempfile
    chemin = os.path.join(tempfile.gettempdir(), "mon_ia_compte.db")
    with open(chemin, "wb") as f:
        f.write(blob)
    n = sqlite3.connect(chemin).execute("select count(*) from facts").fetchone()[0]
    os.remove(chemin)
    return n


def restaurer():
    """Récupère la mémoire depuis GitHub au démarrage. Renvoie le nombre de fichiers."""
    if not actif():
        ETAT["erreur"] = "variables MON_IA_GH_* absentes"
        print("[sauvegarde] inactive : variables MON_IA_GH_* absentes")
        return 0
    cfg = _cfg()
    try:
        info = _api(cfg)
    except Exception as e:
        ETAT["erreur"] = "lecture : %s" % e
        print("[sauvegarde] lecture impossible :", e)
        return 0
    if not info or not info.get("content"):
        return 0
    brut = base64.b64decode(info["content"])
    restaures = 0
    ETAT["actif"] = True
    with zipfile.ZipFile(io.BytesIO(brut)) as z:
        for nom in z.namelist():
            cible = os.path.join(DONNEES, nom)
            # on n'écrase une base locale que si elle est vide ou plus pauvre
            if nom == "knowledge.db" and os.path.exists(cible) and os.path.getsize(cible) > 0:
                try:
                    import sqlite3
                    locale = sqlite3.connect(cible).execute("select count(*) from facts").fetchone()[0]
                    distante = _compter_faits(z.read(nom))
                    if locale >= distante:
                        print("[sauvegarde] base locale conservée (%d faits)" % locale)
                        continue
                except Exception:
                    pass
            os.makedirs(os.path.dirname(cible), exist_ok=True)
            with open(cible, "wb") as f:
                f.write(z.read(nom))
            restaures += 1
    ETAT["restaures"] = restaures
    ETAT["derniere_restauration"] = time.strftime("%Y-%m-%d %H:%M:%S")
    print("[sauvegarde] %d fichier(s) récupérés depuis GitHub" % restaures)
    return restaures


def demarrer(intervalle=1200):
    """Sauvegarde en fond, toutes les 20 minutes."""
    if not actif():
        return None

    def boucle():
        while True:
            time.sleep(intervalle)
            sauvegarder()

    t = threading.Thread(target=boucle, daemon=True, name="sauvegarde-github")
    t.start()
    print("[sauvegarde] active — toutes les %d min vers %s" % (intervalle // 60, _cfg()["repo"]))
    return t

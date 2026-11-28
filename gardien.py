"""
Gardien — surveille le lien public et le répare tout seul.

Le problème : les liens rapides Cloudflare (trycloudflare.com) meurent sans
prévenir, et le site affiche alors une erreur 530 anglaise.

La solution : ce programme tourne en fond. Toutes les 60 secondes il vérifie
le lien public. S'il ne répond plus, il :
  1. relance le tunnel,
  2. récupère la nouvelle adresse,
  3. la réécrit dans cloudflare_worker.js,
  4. renvoie le Worker chez Cloudflare,
  5. revérifie que le site répond.

L'adresse permanente https://mon-ia.mon-ia-ai.workers.dev ne change jamais :
c'est le Worker qui bouge derrière, pas vous.

Usage :
    python gardien.py            (surveillance continue)
    python gardien.py --une-fois (vérifie et répare une seule fois)
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error

RACINE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(RACINE, "data", "gardien.json")
JOURNAL = os.path.join(RACINE, "data", "gardien.log")
WORKER_LOCAL = os.path.join(RACINE, "cloudflare_worker.js")

DEFAUT = {
    "url_publique": "https://mon-ia.mon-ia-ai.workers.dev",
    "anti_veille": 600,          # ping toutes les 10 min pour ne pas s'endormir
    "worker_nom": "mon-ia",
    "compte_id": "",
    "token": "",
    "intervalle": 60,
    "port_local": 8765,
}


def charger():
    cfg = dict(DEFAUT)
    if os.path.exists(CONFIG):
        try:
            with open(CONFIG, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    for cle, var in (("compte_id", "MON_IA_CF_COMPTE"), ("token", "MON_IA_CF_TOKEN"),
                     ("url_publique", "MON_IA_URL_PUBLIQUE")):
        if os.environ.get(var):
            cfg[cle] = os.environ[var]
    return cfg


def journal(msg):
    ligne = time.strftime("[%H:%M:%S] ") + msg
    try:
        os.makedirs(os.path.join(RACINE, "data"), exist_ok=True)
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(ligne + "\n")
    except Exception:
        pass
    print(ligne, flush=True)


def code(url, delai=15):
    """Code HTTP d'une adresse, 0 si injoignable."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MonIA-Gardien/1.0"})
        with urllib.request.urlopen(req, timeout=delai) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def tunnel_vivant():
    """Un cloudflared tourne-t-il déjà ? (Linux, macOS et Windows)"""
    try:
        if os.name == "nt":
            sortie = subprocess.run(["tasklist", "/FI", "IMAGENAME eq cloudflared.exe"],
                                    capture_output=True, text=True, timeout=10,
                                    creationflags=0x08000000)
            return "cloudflared.exe" in (sortie.stdout or "").lower()
        sortie = subprocess.run(["pgrep", "-f", "cloudflared tunnel"],
                                capture_output=True, text=True, timeout=10)
        return bool(sortie.stdout.strip())
    except Exception:
        return False


def lancer_tunnel(port):
    """Démarre un nouveau tunnel rapide et renvoie son adresse."""
    binaire = "cloudflared"
    for candidat in (os.path.join(RACINE, "cloudflared.exe"),
                     os.path.join(os.path.dirname(RACINE), "cloudflared.exe"),
                     os.path.join(RACINE, "cloudflared"),
                     os.path.join(os.path.dirname(RACINE), "cloudflared"),
                     r"C:\cloudflared\cloudflared.exe"):
        if os.path.exists(candidat):
            binaire = candidat
            break
    journal_tmp = os.path.join(tempfile.gettempdir(), "gardien_tunnel.log")
    try:
        os.remove(journal_tmp)
    except FileNotFoundError:
        pass
    with open(journal_tmp, "w") as sortie:
        subprocess.Popen([binaire, "tunnel", "--url", "http://localhost:%d" % port,
                          "--no-autoupdate", "--protocol", "http2"],
                         stdout=sortie, stderr=subprocess.STDOUT,
                         start_new_session=True)
    for _ in range(20):
        time.sleep(2)
        try:
            with open(journal_tmp, encoding="utf-8", errors="ignore") as f:
                trouve = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", f.read())
            if trouve:
                adresse = trouve.group(0)
                if code(adresse + "/api/ping", 10) == 200:
                    return adresse
        except Exception:
            pass
    return None


def ecrire_backend(adresse):
    if not os.path.exists(WORKER_LOCAL):
        return False
    with open(WORKER_LOCAL, encoding="utf-8") as f:
        src = f.read()
    nouveau, n = re.subn(r'const BACKENDS = \[[^\]]*\]',
                         'const BACKENDS = [\n  "%s",  // réparé par le gardien\n' % adresse
                         + '  // "https://mon-ia-xxxx.onrender.com",  // adresse permanente si un jour tu en as une\n]',
                         src, count=1)
    if not n:
        return False
    with open(WORKER_LOCAL, "w", encoding="utf-8") as f:
        f.write(nouveau)
    return True


def deployer(cfg):
    """Renvoie le Worker chez Cloudflare avec le backend à jour."""
    src = WORKER_LOCAL
    tmp = "/tmp/gardien_worker.js"
    try:
        import shutil
        shutil.copyfile(src, tmp)
        cmd = ["curl", "-s", "-m", "60", "-X", "PUT",
               "https://api.cloudflare.com/client/v4/accounts/%s/workers/scripts/%s"
               % (cfg["compte_id"], cfg["worker_nom"]),
               "-H", "Authorization: Bearer %s" % cfg["token"],
               "-F", 'metadata={"main_module":"worker.js","compatibility_date":"2025-01-01"};type=application/json',
               "-F", "worker.js=@%s;filename=worker.js;type=application/javascript+module" % tmp]
        sortie = subprocess.run(cmd, capture_output=True, text=True, timeout=90).stdout
        return '"success":true' in sortie.replace(" ", "")
    except Exception as e:
        journal("déploiement impossible : %s" % e)
        return False


def backend_permanent(cfg):
    """Si le Worker pointe vers un vrai serveur (pas un tunnel), on le préfère."""
    adresse = adresse_reelle(cfg)
    if adresse and "trycloudflare.com" not in adresse:
        journal("backend permanent détecté : %s — je vérifie" % adresse.split("/")[2])
        return adresse
    return ""


def reparer(cfg):
    journal("réparation en cours…")
    permanent = backend_permanent(cfg)
    if permanent and code(permanent + "/api/ping", 90) == 200:
        journal("le serveur permanent répond : aucune réparation nécessaire")
        return True
    if not tunnel_vivant():
        journal("tunnel absent : je le relance")
    adresse = lancer_tunnel(cfg["port_local"])
    if not adresse:
        journal("échec : aucun tunnel n'a démarré")
        return False
    journal("nouveau tunnel : %s" % adresse)
    if not ecrire_backend(adresse):
        journal("échec : cloudflare_worker.js introuvable")
        return False
    if cfg["token"] and cfg["compte_id"]:
        if deployer(cfg):
            journal("Worker redéployé")
        else:
            journal("Worker NON redéployé (vérifie le jeton)")
    else:
        journal("pas de jeton : mets MON_IA_CF_TOKEN pour que je redéploie seul")
    for _ in range(6):
        time.sleep(8)
        if code(cfg["url_publique"] + "/", 20) == 200:
            journal("site public réparé ✔")
            return True
    journal("le site public ne répond toujours pas")
    return False


def adresse_reelle(cfg):
    """Adresse du serveur derrière le Worker (lue dans cloudflare_worker.js)."""
    try:
        with open(WORKER_LOCAL, encoding="utf-8") as f:
            m = re.search(r'const BACKENDS = \[\s*"([^"]+)"', f.read())
        return m.group(1) if m else ""
    except Exception:
        return ""


def maintenir_eveille(cfg):
    """Empêche l'hébergement gratuit de se mettre en veille."""
    adresse = adresse_reelle(cfg)
    if not adresse:
        return
    etat = code(adresse + "/api/ping", 60)
    journal("anti-veille : %s → HTTP %s" % (adresse.split("/")[2], etat or "injoignable"))


def boucle():
    cfg = charger()
    journal("gardien démarré — surveillance de %s toutes les %d s"
            % (cfg["url_publique"], cfg["intervalle"]))
    echecs = 0
    dernier_reveil = 0
    while True:
        if time.time() - dernier_reveil > cfg.get("anti_veille", 600):
            maintenir_eveille(cfg)
            dernier_reveil = time.time()
        etat = code(cfg["url_publique"] + "/", 20)
        if etat == 200:
            if echecs:
                journal("site de nouveau en ligne ✔")
            echecs = 0
        else:
            echecs += 1
            journal("site hors ligne (HTTP %s) — incident n°%d" % (etat or "aucune réponse", echecs))
            if echecs >= 2:
                reparer(cfg)
                echecs = 0
        time.sleep(cfg["intervalle"])


if __name__ == "__main__":
    if "--une-fois" in sys.argv:
        c = charger()
        etat = code(c["url_publique"] + "/", 20)
        journal("état actuel du site public : HTTP %s" % (etat or "injoignable"))
        if etat != 200:
            reparer(c)
    else:
        boucle()

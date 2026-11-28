#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SUPERVISEUR — relance le serveur s'il s'arrête, quoi qu'il arrive.

    bash run.sh        (ou : python3 superviseur.py)

Le serveur écrit dans data/server.log ; toute erreur fatale est relancée
automatiquement au bout de 2 secondes.
"""
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, "data", "server.log")
os.makedirs(os.path.dirname(LOG), exist_ok=True)

while True:
    with open(LOG, "a", encoding="utf-8") as log:
        log.write(f"\n=== démarrage {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        log.flush()
        try:
            code = subprocess.call([sys.executable, "-u", "server.py"],
                                   cwd=BASE, stdout=log, stderr=subprocess.STDOUT)
        except KeyboardInterrupt:
            print("arrêt demandé")
            break
        log.write(f"=== serveur arrêté (code {code}) — relance dans 2 s ===\n")
    print(f"serveur arrêté (code {code}), relance dans 2 s…")
    time.sleep(2)

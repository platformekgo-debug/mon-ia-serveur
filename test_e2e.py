# -*- coding: utf-8 -*-
"""Tests de bout en bout de la base de données infinie."""
import json
import urllib.request

import os
BASE = "http://localhost:" + os.environ.get("PORT", "8765")


def post(path, data):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return json.loads(r.read().decode())


tests = [
    ("Chat normal", "/api/chat", {"message": "salut"}, None),
    ("Retenir un fait", "/api/chat",
     {"message": "retiens que Korhogo est la ville où vit l'utilisateur"}, None),
    ("Retrouver le fait", "/api/chat",
     {"message": "c'est quoi Korhogo"}, "base locale"),
    ("Wikipédia Einstein", "/api/chat",
     {"message": "qui est Albert Einstein"}, "Wikipédia"),
    ("Wikipédia photosynthèse", "/api/chat",
     {"message": "c'est quoi la photosynthèse"}, ("Wikipédia", "base locale")),
    ("Web forcé (DDG+Jina)", "/api/chat",
     {"message": "cherche sur le web dernière actualité Côte d'Ivoire"}, "DuckDuckGo + Jina Reader"),
    ("Météo via web", "/api/chat",
     {"message": "il fait quel temps à Korhogo"}, None),
    ("Heure dynamique", "/api/chat", {"message": "quelle heure est-il"}, None),
    ("Blague", "/api/chat", {"message": "raconte une blague"}, None),
    ("Inconnu", "/api/chat", {"message": "xyzabc trucmuche"}, None),
]

ok = 0
# Un résultat web peut être servi depuis le cache local (source « base locale ») :
# c'est le comportement voulu — on l'accepte aussi.
WEB_ALIASES = {"DuckDuckGo + Jina Reader", "base locale"}
for name, path, data, want_source in tests:
    try:
        d = post(path, data)
        src = d.get("source", "-")
        line = f"[{d['intent']:14}] {name:26} -> {d['reply'][:75].replace(chr(10), ' ')}"
        allowed = want_source if isinstance(want_source, tuple) else (want_source,)
        if want_source and src not in allowed and not (
                want_source in WEB_ALIASES and src in WEB_ALIASES):
            line += f"  !! attendu: {want_source}"
        else:
            ok += 1
        print(line)
    except Exception as e:
        print(f"ERREUR {name}: {e}")

kb = get("/api/knowledge")
print(f"\nBase de données : {kb['count']} fait(s)")
for f in kb["facts"]:
    print(f"  - [{f['source']}] {f['question']} => {f['answer'][:60]}")

st = get("/api/status")
print(f"\nStatus : {json.dumps(st, ensure_ascii=False)}")
print(f"\n{ok}/{len(tests)} tests OK")

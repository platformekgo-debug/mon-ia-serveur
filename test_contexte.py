# -*- coding: utf-8 -*-
"""Test de conversation multi-tours : contexte, relances, calcul, mémoire."""
import sys
import time
from ai_engine import ChatAI

ai = ChatAI()
ai.ensure_trained()
ai.reset_chat()

CONV = sys.argv[1:] or [
    "salut",
    "je m'appelle Moussa",
    "on dit quoi",
    "qui est Alassane Ouattara ?",
    "quel âge a-t-il ?",
    "quelle est la capitale du Niger ?",
    "et le Mali ?",
    "raconte une blague",
    "encore",
    "mdr",
    "encore une",
    "j'aime le football",
    "et toi ?",
    "combien font 15% de 2000",
    "où se trouve Korhogo ?",
    "tu sais qui a gagné la CAN 2024 ?",
    "comment faire le garba ?",
    "quel est mon nom ?",
    "c'est quoi ton nom",
    "quel est ton sport préféré",
    "retiens que mon frère s'appelle Ali",
    "qui est mon frère ?",
    "tu connais Bouaké ?",
    "je suis triste",
    "de quoi on parlait ?",
]

for msg in CONV:
    t = time.time()
    r = ai.respond(msg)
    dt = time.time() - t
    reply = r.get("reply", "").replace("\n", " ⏎ ")
    extra = f" [ctx: {r['contexte']}]" if r.get("contexte") else ""
    src = f" ({r['source']})" if r.get("source") else ""
    print(f"👤 {msg}\n🤖 [{r.get('intent')}{src}{extra} {dt:.1f}s] {reply[:170]}\n")

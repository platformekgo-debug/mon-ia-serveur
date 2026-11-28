# Mon IA — assistant local en français qui apprend en ligne

Lancer : `python3 server.py` puis ouvrir http://localhost:8765

## Ce qu'elle sait faire
- **Réponses instantanées (hors ligne, quelques millisecondes)** : capitales, monnaies,
  continents et pays de 158 pays, 68 villes, monnaie des 8 pays de la zone franc.
- **Conversation** : mémoire du nom, du sujet, relances (« encore », « et toi ? »,
  « dis-m'en plus »), anaphores (« quel âge a-t-il ? », « où est-il né ? »), récapitulatif.
- **Calculatrice** : « combien font 15% de 2000 », « racine de 144 », puis « fois 3 ».
- **Météo en direct** (wttr.in, Korhogo par défaut), puis « et à Abidjan ? ».
- **Traduction** : « comment dit-on merci en anglais » (Google, puis MyMemory en secours).
- **Culture générale** : base locale (387 faits) → Wikipédia → DuckDuckGo + Jina Reader.
- **Questions de date** : « quand le Mali a-t-il été indépendant ? » → phrase datée de l'article.
- **S'apprend elle-même les réponses** : toute question inconnue est cherchée en ligne,
  contrôlée, mémorisée, puis intégrée à son réseau de neurones.

## Entraînement automatique, en continu
Le serveur lance au démarrage un entraîneur qui tourne tant qu'il est allumé :
1. il étudie les **739 questions** de `data/curriculum.txt` (capitales, monnaies, villes,
   sciences, histoire, musique, sport, culture ivoirienne, démarches, religions, IA,
   agriculture, santé…) ;
2. le programme fini, il **explore Wikipédia au hasard**, indéfiniment ;
3. toutes les 15 connaissances, il les **intègre au réseau** et se réentraîne.
Suivi : http://localhost:8765/api/selftrain · désactiver : `MON_IA_AUTO=0 python3 server.py`

## Fichiers
| Fichier | Rôle |
|---|---|
| `ai_engine.py` | moteur : réseau de neurones, contexte, calculatrice, météo |
| `facts_engine.py` | réponses instantanées (tables pays/villes) |
| `llm_bridge.py` | pont vers un grand modèle (DeepSeek, Groq, OpenAI, Ollama) |
| `python_sandbox.py` | bac à sable : exécution isolée de code Python |
| `code_writer.py` | écrit le programme adapté à la question |
| `deep_research.py` | recherche multi-étapes (cherche, lit, relance) |
| `online_answers.py` | recherche en ligne multi-sources + traduction |
| `self_trainer.py` | entraîneur automatique continu |
| `corpus_seed.py` | les 363 connaissances que je lui transmets (à lancer une fois) |
| `make_curriculum.py` | génère `data/curriculum.txt` |
| `contexts_pack.py` | ajoute/patche les contextes de conversation |
| `knowledge_base.py` | base SQLite infinie + Wikipédia |
| `web_search.py` | DuckDuckGo (+ API Instant Answer) et Jina Reader |
| `server.py` | serveur web et API |
| `static/index.html` | interface |
| `test_e2e.py` / `test_contexte.py` | tests |

## Commandes dans le chat
`je m'appelle …` · `retiens que …` · `apprends phrase = réponse` · `base` ·
`dis-m'en plus` · `encore` · `de quoi on parlait ?`

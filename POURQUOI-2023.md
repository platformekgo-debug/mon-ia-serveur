# Pourquoi l'IA disait « 2023 » — et ce qui a été corrigé

## La réponse courte

Aucun modèle ne « sait » l'actualité : il est **figé à la date de sa fabrication**.
Un modèle entraîné en 2023 ne connaîtra jamais 2025. Ce n'est pas un bug de ton
IA, c'est la nature d'un grand modèle.

Le vrai bug, lui, était **dans mon code** : je ne lui disais pas la date du jour.
Il devinait. Preuve : à la question « quelle est la date aujourd'hui ? », il a
répondu **« mercredi 10 juillet 2024 »** — un jour qui n'existait pas.

---

## Ce qui a été corrigé (28/11/2026)

| Problème | Correction | Vérifié |
|---|---|---|
| Il inventait la date | La vraie date est injectée dans chaque prompt | « samedi 28 novembre 2026 » ✔ |
| Il répondait avec sa mémoire périmée | Recherche web automatique sur les questions d'actualité | « John Dramani Mahama » ✔ |
| DuckDuckGo nous bloquait | **Google Actualités RSS** en secours | 4 résultats ✔ |
| Le quota gratuit était épuisé | L'entraîneur consommait 960 requêtes/jour | ramené à 288/jour |
| NVIDIA n'était pas prioritaire | 3 modèles NVIDIA en tête de rotation | fait |

---

## Le vrai plafond : le quota gratuit

Message exact reçu d'OpenRouter :

```
Rate limit exceeded: free-models-per-day.
Add 10 credits to unlock 1000 free model requests per day
```

| Situation | Modèles gratuits par jour |
|---|---|
| Compte jamais crédité | ~50 (déjà épuisés aujourd'hui) |
| Compte crédité **une fois** de 10 $ | **1000 par jour** |
| Chat payant (DeepSeek) | marche toujours, ~0,000005 $ le message |

### Les trois solutions

**1. Ajouter 10 $ une seule fois** (≈ 6 000 F CFA)
→ 1000 requêtes gratuites **par jour, à vie**, sur les 10 modèles `:free`.
C'est la solution la plus rentable : le crédit n'est pas consommé par les
modèles gratuits, il sert seulement à débloquer le quota.
→ https://openrouter.ai/credits

**2. Clé Google AI Studio** (gratuite, sans carte, sans plafond quotidien dur)
→ Les modèles Gemini ont des quotas généreux et une mémoire récente.
→ https://aistudio.google.com/apikey
→ Il me suffit de l'ajouter comme second fournisseur.

**3. Attendre demain** — le quota se réinitialise chaque jour (UTC).

---

## Ce qui a été mesuré en direct (28/11, 14 h)

| Question | Avant | Après |
|---|---|---|
| « quelle est la date aujourd'hui ? » | mercredi **10 juillet 2024** | **samedi 28 novembre 2026** ✔ |
| « qui est le président du Ghana en 2026 ? » | Nana Akufo-Addo (faux) | **John Dramani Mahama** ✔ |
| Sources utilisées | aucune | Wikipédia FR+EN, Google Actualités |
| Si les sources manquent | inventait | **« je n'ai pas trouvé »** ✔ |

La dernière ligne est la plus importante : une IA qui avoue est plus utile
qu'une IA qui invente. C'est ce qui différencie ton IA de DeepSeek brut.

## Comment ça marche maintenant

```
Question posée
    │
    ├─► est-ce une question d'actualité ? (prix, président, 2026, nouveau…)
    │       └─► OUI : recherche web d'abord
    │              ├─ DuckDuckGo
    │              └─ si bloqué → Google Actualités RSS
    │           puis les infos lues + la date du jour sont données au modèle
    │
    ├─► grand modèle GRATUIT d'abord (NVIDIA → NVIDIA → NVIDIA → Ernie → Gemma)
    │       └─ quota épuisé ? → grand modèle payant (DeepSeek)
    │
    └─► clé absente ? → cerveau local + base de connaissances
```

## Vérifier l'état à tout moment

```
GET /api/gratuit     → quota gratuit épuisé ou non, modèle visé
GET /api/trainer     → ce que l'entraîneur a appris, budget consommé
```

---

## Modèles NVIDIA utilisés, dans l'ordre

| Modèle | Contexte | Rôle |
|---|---|---|
| `nvidia/nemotron-3.5-lightning:free` | 1 000 000 | réponses rapides |
| `nvidia/nemotron-3.5-super-vl:free` | 1 000 000 | longues analyses |
| `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | 256 000 | raisonnement |
| `baidu/ernie-5.5-flash-preview:free` | 1 024 000 | secours |
| `google/gemma-4-31b-it:free` | 262 144 | secours |

Les trois premiers sont NVIDIA, comme demandé. La rotation passe au suivant
automatiquement si l'un refuse.

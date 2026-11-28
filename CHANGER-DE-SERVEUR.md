# Changer de serveur — mettre mon IA en ligne pour de bon

> Le problème que ça règle : sur le PC de la maison, l'IA n'est joignable que
> par un tunnel jetable qui meurt → erreur 530. Sur Render, elle tourne sur un
> vrai serveur, allumé en permanence, avec **une adresse fixe**.

---

## Ce que tu obtiens

| Avant (ton PC) | Après (Render) |
|---|---|
| `trycloudflare.com` qui change et meurt | `https://mon-ia.onrender.com` fixe |
| erreur 530 / 1033 | plus de tunnel, donc plus d'erreur |
| PC allumé obligatoire | tourne même PC éteint |
| 0 € | 0 € (sans carte bancaire) |

**Limite honnête** : le gratuit Render s'endort après 15 minutes sans visite et
met 30–60 s à se réveiller. Le gardien corrige ça (il envoie un signe de vie
toutes les 10 minutes). La 1re visite du matin peut donc mettre une minute.

---

## ✅ Déjà fait pour toi

Le dépôt existe et contient le code :

**https://github.com/platformekgo-debug/mon-ia-serveur** (privé)

Tes deux autres dépôts (`ile-mysterieuse`, `TLE-D`) n'ont pas été touchés.
Tu peux donc **sauter l'étape 1** et aller directement à Render.

---

## Étape 1 — (facultatif) Mettre le code sur GitHub toi-même

1. Crée un compte sur **github.com** (gratuit).
2. Bouton vert **New repository** → nom `mon-ia` → **Private** → Create.
3. Sur la page du dépôt : **uploading an existing file**.
4. Glisse **tout le contenu** du dossier `mon-ia` (pas le dossier lui-même :
   les fichiers `.py`, `static/`, `requirements.txt`, `render.yaml`…).
5. **Commit changes**.

> ⚠️ Avant d'envoyer, vérifie que `data/llm.json` et `data/gardien.json`
> ne contiennent pas ta clé. Le fichier `.gitignore` fourni les exclut, mais
> GitHub ignore le `.gitignore` lors d'un glisser-déposer manuel :
> **supprime ces deux fichiers de la liste** si tu les vois.

---

## Étape 2 — Déployer sur Render (3 min)

1. **render.com** → *Get Started* → **connexion avec GitHub** (aucune carte).
2. **New +** → **Web Service** → choisis le dépôt `mon-ia`.
3. Render remplit tout seul grâce au `render.yaml`. Vérifie :

| Champ | Valeur |
|---|---|
| Language | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python server.py` |
| Instance Type | **Free** |

4. **Environment** → ajoute tes variables :

| Clé | Valeur |
|---|---|
| `MON_IA_LLM_KEY` | ta clé `sk-or-v1-…` |
| `MON_IA_LLM_PROVIDER` | `openrouter` |
| `MON_IA_LLM_MODEL` | `deepseek/deepseek-chat` |
| `MON_IA_AUTOTRAIN` | `1` |
| `MON_IA_NOBROWSER` | `1` |
| `MON_IA_GH_TOKEN` | ton jeton GitHub `ghp_…` |
| `MON_IA_GH_REPO` | `platformekgo-debug/mon-ia-serveur` |
| `MON_IA_GH_CHEMIN` | `sauvegarde` |

5. **Create Web Service** → attends 2–4 minutes de construction.

Ton adresse s'affiche en haut : **`https://mon-ia-xxxx.onrender.com`**.
Teste-la : elle doit afficher l'interface.

---

## Étape 3 — Brancher l'adresse permanente (1 min)

Dans `cloudflare_worker.js`, mets l'adresse Render **en premier** :

```js
const BACKENDS = [
  "https://mon-ia-xxxx.onrender.com",                        // ← permanent
  "https://junior-monitoring-fitted-additionally.trycloudflare.com", // secours
];
```

Puis, pour que ton adresse `mon-ia.mon-ia-ai.workers.dev` continue de marcher
**et** que le gardien n'efface pas cette ligne, déploie une fois :

```bash
cd mon-ia
python3 -c "import gardien; gardien.deployer(gardien.charger())"
```

> Le gardien ne réécrit la liste que s'il doit relancer un tunnel. Si Render
> répond, il n'y touche pas.

### Variante plus propre (recommandée)

Utilise une **variable du Worker** au lieu de modifier le fichier :
Cloudflare → Workers & Pages → `mon-ia` → Settings → Variables →
ajoute `BACKENDS` = `https://mon-ia-xxxx.onrender.com`.
Le code la lit déjà en priorité : plus rien à redéployer.

---

## Étape 4 — Vérifier

```
https://mon-ia.mon-ia-ai.workers.dev/          → l'interface
https://mon-ia.mon-ia-ai.workers.dev/api/ping  → {"ok":true}
```

Et dans l'interface : ⚙️ → 📚 Entraînement → les compteurs doivent monter
toutes les 15 secondes.

---

## Ce que le gardien fait dans ce nouveau monde

| Situation | Sa réaction |
|---|---|
| Render répond | il envoie un signe de vie toutes les 10 min (l'empêche de dormir) |
| Render est endormi | il attend le réveil, réessaie |
| Render est mort | il relance un tunnel **en secours** et redéploie le Worker |
| Le lien public tombe | il répare en moins de 2 minutes |

---

## Combien ça coûte vraiment

| Poste | Coût |
|---|---|
| Render free | **0 F CFA** |
| Cloudflare Worker | **0 F CFA** |
| Modèles `:free` pour l'entraînement | **0 F CFA** |
| DeepSeek pour les réponses difficiles | ~0,000005 $ par message |

Si un jour tu veux zéro réveil et zéro attente : Render Starter, 7 $/mois.

---

## Ce qu'il faut retenir

Sur Render, **le serveur est chez eux, pas chez toi**. Ton PC peut être éteint,
ton IA répond quand même, et le tunnel disparaît de l'équation → **plus jamais
de 530.**


---

## La mémoire survit aux redémarrages

Sur le gratuit, le disque est effacé à chaque redémarrage : sans rien, l'IA
oublierait ses 536 faits. Le module `sauvegarde_github.py` règle ça :

| Moment | Action |
|---|---|
| démarrage | récupère la mémoire depuis le dépôt (6 fichiers) |
| toutes les 20 min | renvoie la mémoire mise à jour |
| après un redémarrage | l'IA retrouve tout ce qu'elle a appris |

**Testé pour de vrai** : dossier vidé, `restaurer()` → 536 faits récupérés,
y compris les dernières leçons (« Où se trouve la ville de Lomé »).

Le fichier envoyé s'appelle `sauvegarde/mon-ia-data.zip` (196 Ko).
Il contient `knowledge.db`, `intents.json`, `learned.json`, `memory.json`,
`corpus_auto.txt`, `autotrain.json`. **Aucune clé** n'y figure.

> Le dépôt est **privé** : personne d'autre ne voit ta base de connaissances.

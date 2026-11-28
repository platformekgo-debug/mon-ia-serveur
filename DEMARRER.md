# Mon IA — serveur réel, chez vous

Ce dossier est une **application complète** : le serveur, l'interface, le réseau de neurones,
les connaissances apprises et l'entraîneur automatique. Tout fonctionne en local.

---

## 0. WINDOWS — la méthode qui marche à tous les coups

**Erreur fréquente :** lancer `python server.py` depuis `C:\Windows\System32`.
Windows cherche alors le fichier dans System32, où il n'est pas.
Il faut d'abord **aller dans le dossier de l'IA**.

### Méthode A — sans taper de commande (recommandée)
1. Ouvrez l'Explorateur et allez dans le dossier **mon-ia** (celui qui contient `server.py`).
2. Cliquez dans la **barre d'adresse** en haut, effacez le chemin, tapez `cmd` puis **Entrée**.
   → Une fenêtre noire s'ouvre **déjà dans le bon dossier**.
3. Tapez : `python server.py`

### Méthode B — double-clic
Double-cliquez sur **`DEMARRER.bat`** dans le dossier : il lance tout et ouvre le navigateur.

### Méthode C — une seule ligne (si le dossier est dans Téléchargements)
```
cd /d "%USERPROFILE%\Downloads\mon-ia" && python server.py
```
Si vous avez décompressé ailleurs, remplacez le chemin. Pour vérifier où vous êtes :
```
dir server.py
```
Cette commande doit afficher `server.py`. Si elle répond « fichier introuvable »,
ce n'est pas le bon dossier.

## Nouveaux outils (version du 27/11)

Votre IA sait maintenant faire trois choses de plus.

### 🐍 Le bac à sable Python (Code Interpreter)

Elle **écrit un vrai programme**, l'exécute et donne le résultat exact. Si le
programme plante, elle le corrige et recommence (jusqu'à 3 essais).

Essayez :
```
calcule la somme des carrés de 1 à 1000
quelle est la moyenne des notes 12, 15, 9, 18, 14
écris un programme qui calcule la factorielle de 30
aire d'un cercle de rayon 7
intérêts sur 500000 à 5% pendant 10 ans
combien de secondes dans 3 heures
simule 1000 lancers de dé
les 50 premiers nombres premiers
PGCD de 48 et 18
```
Cliquez sur « 🐍 Voir le programme exécuté » dans la réponse pour lire le code.

Sécurité : le programme tourne dans un sous-processus isolé, avec 8 secondes
maximum, un dossier temporaire jeté après usage, et un refus net de tout code
qui touche aux fichiers, au système ou au réseau.

### 🔎 La recherche multi-étapes (Deep Research)

Elle ne se contente plus d'une seule recherche : elle **décompose la question**,
lit les pages, **constate ce qui lui manque** et **relance une recherche plus
précise** — puis répond seulement quand elle a toutes les pièces.

Demandez explicitement :
```
recherche approfondie sur le prix du cacao en Côte d'Ivoire
fais une enquête sur l'histoire de Korhogo
recherche multi-étapes : qui a inventé le téléphone et en quelle année
```
Les étapes s'affichent en direct dans la conversation (🔎), et les sources
sont listées à la fin.

### 🦆 DuckDuckGo renforcé

La couche de recherche essaie maintenant trois portes d'entrée DuckDuckGo
(Lite, HTML, Instant Answer), dans l'ordre, avec cache et pauses automatiques
quand le service nous ralentit. Aucune clé d'API n'est nécessaire.

## Rendre l'IA aussi bavarde que DeepSeek (le grand modèle)

Soyons clairs sur ce qu'est cette IA :

| | Votre IA (sans clé) | DeepSeek / ChatGPT |
|---|---|---|
| Taille du cerveau | 2 couches, ~150 intentions | des centaines de milliards de paramètres |
| Calculs exacts, bac à sable | ✅ oui | ⚠️ variable |
| Mémoire de vos faits | ✅ oui, chez vous | ❌ non |
| Hors ligne | ✅ oui | ❌ non |
| Conversation libre, rédaction, explications | limitée | ✅ excellente |

Pour la conversation libre, il faut **brancher un grand modèle**. C'est prévu :
bouton **⚙️** en haut à droite du chat.

### Trois façons de le faire

**1. Groq — gratuit et immédiat (recommandé pour essayer)**
1. Allez sur https://console.groq.com/keys et créez un compte gratuit.
2. Créez une clé, copiez-la.
3. Dans le chat : **⚙️ → Fournisseur : Groq (gratuit) → collez la clé → Tester**.
   Réponse attendue : `✅ Connexion réussie`.

**2. DeepSeek — le vrai cerveau de DeepSeek, très bon marché**
1. https://platform.deepseek.com/api_keys → créez une clé (quelques centimes
   suffisent pour des centaines de messages).
2. **⚙️ → Fournisseur : DeepSeek (API) → collez la clé → Tester**.

**3. Ollama — 100 % local, gratuit, sans compte**
1. Installez https://ollama.com/download puis, dans une invite :
   ```
   ollama pull qwen2.5:3b
   ```
2. **⚙️ → Fournisseur : Ollama (local, gratuit) → Tester**.
   Il faut ~8 Go de RAM. C'est plus lent, mais rien ne quitte votre PC.

### Ce qui change une fois la clé en place

- Elle répond comme un grand modèle : explications, rédaction, raisonnement.
- Elle **garde ses outils** : le calcul et le bac à sable Python passent toujours
  en premier (un résultat exact vaut mieux qu'une phrase plausible), et la
  recherche multi-étapes reste disponible.
- Elle **garde sa mémoire** : votre prénom, vos faits (« retiens que… »), le
  sujet en cours sont transmis au modèle à chaque message.
- Si la clé est mauvaise ou le réseau coupé, elle **ne vous laisse jamais sans
  réponse** : elle répond avec son cerveau local et affiche une fois la raison.

Pour revenir au fonctionnement 100 % local : **⚙️ → Mode local**.

## Tableau de bord (bouton ⚙️ en haut du chat)

Quatre onglets, tout est réglable sans toucher au code :

| Onglet | Ce que vous y faites |
|---|---|
| 🧠 **Cerveau** | choisir le fournisseur, coller la clé, tester, revenir au mode local |
| 📚 **Entraînement** | voir ce qu'elle apprend, régler le budget (5–200 questions/heure) et le rythme (5–120 s), mettre en pause |
| 🔎 **Recherche** | état de DuckDuckGo, cache, et l'ordre exact des sources utilisées |
| 📊 **Statistiques** | intentions, phrases modèles, faits en base, précision, vocabulaire, version |

### Elle apprend toute seule — et gratuitement

L'auto-entraînement utilise **uniquement les modèles `:free`** de votre clé
(Ernie, Nemotron, Gemma…). **Aucun crédit consommé.**

Ce qu'il fait toutes les 15 à 20 secondes :
1. prend une question du curriculum qu'elle ne sait pas encore ;
2. la pose à un modèle gratuit ;
3. range la réponse dans sa base, l'ajoute à son corpus ;
4. enseigne une nouvelle intention à son réseau de neurones ;
5. se ré-entraîne en arrière-plan.

Garde-fous : budget horaire, pause de 15 min si le service répond « quota »,
et il ne redemande jamais ce qu'elle sait déjà (compteur « déjà connues »).

Résultat mesuré en 100 secondes : **6 connaissances acquises**, 5 questions
évitées car déjà sues, 7 requêtes sur 40.
## Les questions de chiffres (prix, population, cours)

Une réponse toute faite (« Astuce : notez vos dépenses… ») ne répond pas à
« prix du cacao ». Depuis cette version, ces questions suivent un chemin dédié :

1. **Détection** : prix, cours, taux, coût, population, nombre d'habitants,
   superficie… → jamais de réponse générique.
2. **Cache frais** : un chiffre trouvé il y a moins de 6 heures est réutilisé.
3. **Web d'abord** : recherche multi-étapes, lecture des pages, puis extraction
   du chiffre exact (DeepSeek lit les extraits et cite le montant avec sa devise).
4. **Mémoire du modèle en dernier recours seulement**, et alors avec un
   avertissement : « ⚠️ le web n'a pas répondu, ces chiffres peuvent dater ».
5. **Rien trouvé ?** Elle le dit franchement, avec un lien de recherche direct —
   elle n'invente jamais un chiffre.

Testé :
```
prix du cacao            → 1 200 FCFA/kg (bord champ, source lue en 1 s)
prix du riz en Côte d'Ivoire → 649 F CFA/kg (Numbeo, mis à jour le 26/11/2026)
population de Korhogo    → 363 626 habitants (projection 2026)
```
Si DuckDuckGo est momentanément bloqué (limitation d'IP), la réponse le dit au
lieu de sortir une phrase hors sujet.

## Les adresses, une fois pour toutes

| Ce que vous voulez | L'adresse | Où |
|---|---|---|
| Utiliser l'IA sur votre PC | **http://localhost:8765** | chez vous |
| L'utiliser depuis votre téléphone (même Wi-Fi) | `http://192.168.x.x:8765` (affichée au démarrage) | chez vous |
| **Avoir un lien cliquable, partout dans le monde** | `https://xxxx.trycloudflare.com/?c=CODE` | **créé par `PARTAGER.bat`** |

L'adresse locale ne change jamais : `localhost:8765`. Ce qui change d'une
version à l'autre, c'est ce qu'il y a **derrière** (v3 = DeepSeek + bac à sable
+ recherche multi-étapes). Vérifiez avec le badge en haut à gauche du chat.

### Obtenir un vrai lien public : PARTAGER.bat

1. Double-cliquez sur **`PARTAGER.bat`** (dans le dossier de l'IA).
2. Au premier lancement, il télécharge `cloudflared.exe` (~35 Mo) — une seule fois.
3. Il démarre l'IA, puis affiche dans la fenêtre :

```
   Cherchez ci-dessous la ligne  https://xxxxx.trycloudflare.com
   Ajoutez  /?c=123456  a la fin pour entrer directement.
```

4. Copiez ce lien : **il fonctionne depuis n'importe quel téléphone, n'importe
   où**, sans être sur votre Wi-Fi.

### Un code d'accès automatique

`PARTAGER.bat` génère un code à 6 chiffres et protège l'IA avec :
- sans le code → la page demande le code ;
- avec `?c=CODE` dans le lien → entrée directe (cookie posé, URL nettoyée) ;
- le code change à chaque lancement de `PARTAGER.bat`.

Testé : sans code → 401, mauvais code → 401, bon code → 200 et le chat répond.

⚠️ **Tant que `PARTAGER.bat` tourne, votre IA est sur internet.** Le code la
protège, mais ne partagez le lien qu'avec des personnes de confiance, et coupez
avec `Ctrl+C` quand vous avez fini. Votre PC doit rester allumé.

## Le 404, le badge, et « quelle version tourne ? »

**Un 404 n'est pas une panne** : c'est le serveur qui dit « cette adresse
n'existe pas chez moi ». Un serveur **ancien** ne connaît pas `/api/version` :
c'est justement le signe que la vieille version tourne encore.

### La page qui ne trompe pas : /
Ouvrez simplement http://localhost:8765 — si la page s'affiche, le serveur
tourne. Le badge en haut à gauche donne la version.

### Les 3 adresses de contrôle
| Adresse | Réponse attendue en v3 |
|---|---|
| http://localhost:8765/version | `{"version": "3.0", "build": "2026-11-27"}` |
| http://localhost:8765/api/version | la même chose + la liste des outils |
| http://localhost:8765/nimportequoi | page 404 **en français** avec la version |

Si `/version` renvoie un 404 en anglais (« Error code: 404 »), votre serveur
est **plus ancien que la v3** : c'est la preuve qu'il faut le remplacer.

### La commande qui règle le doute : DIAGNOSTIC.bat
Double-cliquez sur **`DIAGNOSTIC.bat`**. Il affiche :

```
 Server.py ici         : VERSION 3.0 (à jour)
 Port 8765             : occupé par un serveur
 Réponse               : serveur actif, version 3.0
 Autres copies trouvées :
   • mon-ia            VERSION 3.0 (à jour)
```

Et, si plusieurs copies de l'IA existent sur le disque, il les liste — c'est
la cause n°1 des « anciennes versions » : `DEMARRER.bat` lancé depuis un vieux
dossier pendant qu'un autre serveur tourne.

### Dans tous les cas, l'ordre qui marche
1. Double-cliquez **`DIAGNOSTIC.bat`**, lisez les 3 dernières lignes.
2. Fermez toutes les fenêtres noires (`Ctrl+C`).
3. Lancez `DEMARRER.bat` du dossier indiqué par le diagnostic.
4. `Ctrl + F5` sur la page du chat.

## « Je vois toujours l'ancienne version » — la solution

C'est le **cache du navigateur** : il garde l'ancienne page en mémoire et ne
redemande rien au serveur. Trois moyens de le forcer à recharger :

### 1. Le rechargement forcé
Sur la page du chat, appuyez sur :
- **Windows** : `Ctrl` + `F5`  (ou `Ctrl` + `Shift` + `R`)
- **Téléphone** : menu ⋮ → « Actualiser » en gardant le doigt appuyé, ou fermer
  complètement l'onglet et le rouvrir.

### 2. Vérifier la version, en haut à gauche
À côté de « Mon IA », un petit badge affiche la version :

| Ce que vous voyez | Signification |
|---|---|
| `v3 · 2026-11-27` | ✅ vous êtes à jour |
| rien du tout, ou pas de badge | ❌ ancienne page en cache |

### 3. Vérifier depuis le navigateur, sans interface
Ouvrez : http://localhost:8765/api/version

Réponse attendue :
```
{"version": "3.0", "build": "2026-11-27",
 "outils": ["bac_a_sable_python", "recherche_multi_etapes", "duckduckgo", "grand_modele"]}
```
Si vous voyez autre chose, c'est que **le serveur qui tourne n'est pas le bon** :
il faut fermer la fenêtre noire et relancer `DEMARRER.bat` depuis le dossier
fraîchement décompressé.

### Les deux causes possibles, dans l'ordre

1. **L'ancienne fenêtre tourne encore** → votre navigateur parle à l'ancien
   serveur. Fermez *toutes* les fenêtres noires (`Ctrl+C`), puis relancez.
2. **Vous ouvrez le fichier au lieu du serveur** → si l'adresse commence par
   `file:///`, vous regardez un fichier HTML, pas l'application. Il faut passer
   par `http://localhost:8765`.

Depuis cette version, le serveur envoie des en-têtes qui **interdisent la mise
en cache** : le problème ne devrait plus revenir.

## 1. Démarrer — Windows (rappel)

**Double-cliquez sur `DEMARRER.bat`** dans ce dossier. C'est tout.
Il installe numpy si besoin, lance le serveur et ouvre votre navigateur.

> ⚠️ Ne tapez **pas** ces commandes dans la fenêtre Python qui commence par `>>>`.
> Si vous voyez `>>>`, vous êtes dans Python : tapez `exit()` puis Entrée, et
> travaillez dans l'invite de commandes (`C:\Users\...>`).

## 1 bis. Démarrer à la main (Windows, Mac, Linux)

Il faut Python 3.10 ou plus récent : https://www.python.org/downloads/
(sur Windows, cochez **« Add python.exe to PATH »** pendant l'installation)

**Ouvrez l'invite de commandes** (touche Windows → tapez `cmd` → Entrée),
allez dans le dossier avec `cd` puis lancez :

```
cd C:\Users\VotreNom\Downloads\mon-ia
python -m pip install numpy
python server.py
```

L'invite correcte ressemble à `C:\Users\...>` — **jamais** `>>>`.

Vous verrez :

```
[IA] Modèle chargé — {'trained': True, 'intents': 113, ... }
[IA] Serveur démarré sur http://0.0.0.0:8765
```

Ouvrez ensuite votre navigateur à l'adresse :

# http://localhost:8765

C'est **l'application réelle**. Là, tout répond en quelques millisecondes.

Pour arrêter : `Ctrl + C` dans la fenêtre noire.

Si vous préférez un démarrage surveillé (relance automatique en cas d'arrêt) :

```
python superviseur.py
```

---

## 2. Depuis un téléphone (même Wi-Fi)

Le serveur écoute sur toutes les interfaces. Sur le téléphone, ouvrez :

```
http://<adresse-IP-de-votre-ordinateur>:8765
```

Pour trouver l'adresse :
- Windows : `ipconfig` → « Adresse IPv4 » (ex. `192.168.1.12`)
- Mac/Linux : `ifconfig` ou `ip addr`
- Si ça ne répond pas, autorisez Python dans le pare-feu (réseau privé).

---

## 3. Ce qui est inclus

| Élément | Contenu |
|---|---|
| Réseau de neurones | 113 contextes, 966 phrases, 889 mots, précision 99,9 % |
| Base de connaissances | 400 faits (dont 363 que je lui ai transmis) |
| Programme d'étude | 739 questions (`data/curriculum.txt`) |
| Entraîneur | tourne en tâche de fond tant que le serveur est allumé |

L'IA continue donc de s'enrichir toute seule quand le serveur tourne.

Pour suivre sa progression : http://localhost:8765/api/selftrain
Pour l'empêcher d'étudier : lancez avec `MON_IA_AUTO=0 python server.py`
(Windows : `set MON_IA_AUTO=0` puis `python server.py`)

---

## 4. Quelques phrases à essayer

- `que sais-tu faire`
- `quelle est la capitale du Ghana` · `et la monnaie du Japon ?`
- `sur quel continent se trouve le Brésil`
- `comment dit-on merci en anglais`
- `quand le Ghana a-t-il été indépendant`
- `qu'est-ce que la photosynthèse` · `dis-m'en plus`
- `qui est Didier Drogba` · `quel âge a-t-il ?`
- `quel temps fait-il à Korhogo` · `et à Abidjan ?`
- `combien font 15% de 2000` · puis `fois 3`
- `raconte une blague` · `encore` · `et toi ?`
- `je m'appelle …` · `retiens que …` · `apprends salut ça va = Salut, ça va bien !`
- `de quoi on parlait ?`

---

## 5. Ajouter vos propres questions

Ouvrez `data/curriculum.txt`, ajoutez une question par ligne, enregistrez.
L'IA ira chercher la réponse en ligne à sa prochaine boucle et la mémorisera.

---

## 6. Si quelque chose ne va pas

Le journal s'écrit dans `data/server.log` : les dernières lignes disent ce qui s'est passé.
Erreur « numpy manquant » → `python -m pip install numpy`.
Port déjà utilisé → éditez `server.py`, variable `PORT` (8765), choisissez 8766.

## Plus jamais d'erreur Cloudflare (530 / 1033)

Les liens rapides `trycloudflare.com` **meurent sans prévenir** : c'est la cause
de toutes les erreurs que vous avez vues. Le fichier `gardien.py` règle ça.

### Sur votre PC Windows

1. Téléchargez `cloudflared.exe` (Cloudflare) et posez-le dans le dossier `mon-ia`.
2. Double-cliquez **`GARDIEN.bat`**. Laissez la fenêtre ouverte.

Toutes les 60 secondes il vérifie `https://mon-ia.mon-ia-ai.workers.dev`.
Si le site ne répond plus, il :

| Étape | Action |
|---|---|
| 1 | relance le tunnel |
| 2 | récupère la nouvelle adresse |
| 3 | la réécrit dans `cloudflare_worker.js` |
| 4 | redéploie le Worker chez Cloudflare |
| 5 | vérifie que le site répond |

**Vous ne changez jamais de lien.** Le Worker bouge, l'adresse reste.

### Le jeton Cloudflare

Il est lu dans `data/gardien.json` (jamais dans le code) :

```json
{ "compte_id": "…", "token": "…", "intervalle": 60 }
```

Ou par variable d'environnement : `MON_IA_CF_TOKEN` et `MON_IA_CF_COMPTE`.
Pour révoquer le jeton : Cloudflare → My Profile → API Tokens.

### Même quand tout est mort

Le Worker ne laisse plus passer la page d'erreur anglaise de Cloudflare : il
détecte les 530 de son backend et affiche une page française avec un bouton
**Réessayer**.

Vérification manuelle :

```
python gardien.py --une-fois
```

# ☁️ Votre sous-domaine Cloudflare gratuit

## L'adresse

# https://mon-ia.mon-ia-ai.workers.dev

Gratuit, **permanent**, HTTPS, sur votre compte Cloudflare. Il ne dépend ni de
votre PC, ni de cette conversation. Ouvrez-le depuis n'importe où.

## Ce qui a été créé sur votre compte

| Élément | Valeur |
|---|---|
| Compte | `6449e572e6bd0422f11a9e2cf7088b25` (aria ia) |
| Sous-domaine `workers.dev` | **mon-ia-ai** (créé, il n'existait pas) |
| Worker | `mon-ia` (passerelle vers votre IA) |
| Route | `mon-ia.mon-ia-ai.workers.dev` (activée) |

Le compte `Platformekgo@gmail.com` gardait déjà `platformekgo.workers.dev`
(« déjà utilisé » — c'est pour ça que j'ai pris l'autre compte).

## Comment ça marche

```
Votre navigateur
      ↓
https://mon-ia.mon-ia-ai.workers.dev   ← Cloudflare, gratuit, permanent
      ↓
Le Worker « mon-ia » relaie la requête
      ↓
Le serveur Python de l'IA (port 8765)
```

Le Worker est une passerelle : il transmet tout (page, chat, version) et laisse
le serveur Python faire le travail. C'est pour cela que le bac à sable Python et
la recherche multi-étapes continuent de fonctionner.

## Vérifié à l'instant

| Test | Résultat |
|---|---|
| page d'accueil | HTTP 200 — 24 684 octets |
| `/api/version` | `{"version": "3.0", "build": "2026-11-27", ...}` |
| « bonjour » | réponse rédigée |
| « somme des carrés de 1 à 100 » | **338 350** (bac à sable) |
| « prix du cacao » | recherche web, 4,15 s |
| « écris un poème sur Korhogo » | poème rédigé |

## ⚠️ Le point à comprendre

L'adresse Cloudflare est permanente, **mais la dernière étape ne l'est pas** :
le Worker doit joindre le serveur Python. Aujourd'hui il pointe vers le tunnel
temporaire de cette session. Si celui-ci s'arrête, le domaine affichera
« IA injoignable » — pas une erreur DNS.

Pour que le domaine marche toujours, il suffit de changer **une ligne** dans le
Worker (`cloudflare_worker.js`, constante `BACKEND`), et de pointer vers :

1. **votre PC via un tunnel nommé** : `https://mon-ia.votredomaine.com` (nécessite
   un domaine à vous), ou
2. **un hébergement gratuit permanent** : `https://mon-ia-xxxx.onrender.com`
   (voir `HEBERGEMENT-GRATUIT.md`) — c'est la combinaison la plus solide :

```
https://mon-ia.mon-ia-ai.workers.dev   →  https://mon-ia-xxxx.onrender.com
   adresse courte, à vous                 IA qui tourne 24 h/24
```

## Modifier le Worker plus tard

Le fichier `cloudflare_worker.js` est dans le dossier. Après avoir changé
`BACKEND`, redéployez avec votre jeton :

```bash
curl -X PUT "https://api.cloudflare.com/client/v4/accounts/6449e572e6bd0422f11a9e2cf7088b25/workers/scripts/mon-ia" \
  -H "Authorization: Bearer VOTRE_JETON" \
  -F 'metadata={"main_module":"worker.js","compatibility_date":"2026-11-01"};type=application/json' \
  -F 'worker.js=@cloudflare_worker.js;type=application/javascript+module'
```

Ou, plus simplement, dans le tableau de bord :
https://dash.cloudflare.com/?to=/:account/workers-and-pages → `mon-ia` →
**Edit code** → modifier `BACKEND` → **Deploy**.

## Sécurité

Le Worker est public : toute personne ayant l'adresse peut parler à l'IA.
Pour la protéger, ajoutez `MON_IA_CODE` (le code d'accès de `PARTAGER.bat`)
et le Worker laissera passer le cookie comme aujourd'hui.


---

## Mise à jour : plus jamais d'erreur 1033

L'erreur 1033 que vous avez vue venait du **tunnel jetable**, pas du domaine.
Cloudflare coupe ces tunnels after un moment ; le Worker pointait alors vers
une adresse morte, et Cloudflare renvoyait sa propre page d'erreur.

Le Worker a été blindé :

1. il liste plusieurs backends et les essaie **dans l'ordre** (`BACKENDS`) ;
2. si aucun ne répond, il affiche **sa propre page** en français
   « Mon IA — momentanément injoignable », avec un bouton *Réessayer* —
   jamais la page 1033 de Cloudflare.

Test effectué en cassant volontairement le backend : le Worker a bien répondu
par sa page de secours, plus par une erreur Cloudflare.

### Rendre l'adresse inarrêtable

Ajoutez votre hébergement en tête de liste :

```js
const BACKENDS = [
  "https://mon-ia-xxxx.onrender.com",          // ← permanent, 24 h/24
  "https://etc-audience-gaps-suggestions.trycloudflare.com",  // secours
];
```

Puis redéployez (tableau de bord → Workers → `mon-ia` → Edit code → Deploy).
L'adresse `mon-ia.mon-ia-ai.workers.dev` reste la même : c'est tout l'intérêt
de la passerelle.

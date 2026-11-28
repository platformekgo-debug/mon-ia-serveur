# -*- coding: utf-8 -*-
"""
Écrivain de code pour le bac à sable Python.

À partir d'une question en français, l'IA écrit un vrai programme Python
qu'elle exécute ensuite dans python_sandbox.py. Si le programme plante,
elle le corrige et recommence (auto-correction).

Deux voies :
  1. des gabarits éprouvés couvrent les familles de questions classiques
     (somme, moyenne, factorielle, probabilités, conversions, géométrie,
     intérêts, PGCD, Fibonacci, statistiques…) ;
  2. un petit traducteur d'expressions transforme « la somme des carrés de
     1 à 100 » en code Python exécutable.
"""

import ast
import math
import re

import python_sandbox

# ---------------------------------------------------------------------------
# Nombres écrits en toutes lettres
# ---------------------------------------------------------------------------
FR_NUMBERS = {
    "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12,
    "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16, "vingt": 20,
    "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
    "cent": 100, "mille": 1000, "million": 1000000,
}


def norm_numbers(text):
    """« mille » → 1000 ; « deux cents » → 200 (approximatif mais utile)."""
    t = (text or "").lower()
    for word, val in sorted(FR_NUMBERS.items(), key=lambda kv: -len(kv[0])):
        t = re.sub(rf"\b{word}\b", str(val), t)
    return t


def _ints(text):
    """Chiffres écrits en clair en priorité (« un » ne doit pas devenir 1)."""
    nums = re.findall(r"\b\d+\b", text or "")
    if nums:
        return [int(x) for x in nums]
    return [int(x) for x in re.findall(r"\b\d+\b", norm_numbers(text))]


def _floats(text):
    vals = re.findall(r"\d+(?:[.,]\d+)?", text or "")
    if not vals:
        vals = re.findall(r"\d+(?:[.,]\d+)?", norm_numbers(text))
    return [float(v.replace(",", ".")) for v in vals]


def _frange(text):
    """« de 1 à 100 » → (1, 100)."""
    nums = _ints(text)
    m = re.search(r"\bde\s+(\d+)\s+[àa]\s+(\d+)", norm_numbers(text))
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"\b(?:entre|jusqu'[àa])\s+(\d+)\s+(?:et|à|a)\s+(\d+)", norm_numbers(text))
    if m:
        return int(m.group(1)), int(m.group(2))
    if len(nums) >= 2:
        return nums[0], nums[1]
    if len(nums) == 1:
        return 1, nums[0]
    return None


def _list_after(text):
    """« les notes 12, 15, 9, 18 » → [12.0, 15.0, 9.0, 18.0]."""
    label = (r"(?:notes?|valeurs?|nombres?|chiffres?|salaires?|prix|temp[ée]ratures?|"
             r"mesures?|tailles?|[âa]ges?|points?|donn[ée]es?)")
    pattern = label + r"\s*(?:suivantes?\s*)?(?:sont|:|de|=\s*|[ée]gales?\s+[àa])?\s*" + \
              r"((?:\d+(?:[.,]\d+)?\s*(?:[,;/]|et)\s*)*\d+(?:[.,]\d+)?)"
    m = re.search(pattern, text, re.I)
    if m:
        vals = re.findall(r"\d+(?:[.,]\d+)?", m.group(1))
        if len(vals) >= 2:
            return [float(v.replace(",", ".")) for v in vals]
    # liste nue : « 12 15 9 18 14 »
    m = re.search(r"\b((?:\d+(?:[.,]\d+)?\s+){2,}\d+(?:[.,]\d+)?)", text)
    if m and len(re.findall(r"\d+(?:[.,]\d+)?", m.group(1))) >= 3:
        return [float(v.replace(",", ".")) for v in re.findall(r"\d+(?:[.,]\d+)?", m.group(1))]
    return None


def _clean_series(seq):
    out = [v for v in seq if v == v and abs(v) < 1e15]        # NaN/inf écartés
    return out or seq


# ---------------------------------------------------------------------------
# Gabarits : (détecteur, générateur de code)
# ---------------------------------------------------------------------------
def _gen_somme(q):
    if not re.search(r"\bsomme\b|\badditionne|\btotal\b", q):
        return None
    rng = _frange(q)
    if not rng:
        return None
    a, b = rng
    if re.search(r"carr[eé]", q):
        kind, expr = "carrés", "i ** 2"
    elif re.search(r"cube", q):
        kind, expr = "cubes", "i ** 3"
    elif re.search(r"premiers?", q):
        kind, expr = "nombres premiers", "i"
    elif re.search(r"pairs?", q):
        kind, expr = "nombres pairs", "i"
    elif re.search(r"impairs?", q):
        kind, expr = "nombres impairs", "i"
    else:
        kind, expr = "entiers", "i"
    cond = {
        "nombres premiers": f"def _est_premier(n):\n    if n < 2:\n        return False\n"
                            f"    for k in range(2, int(n ** 0.5) + 1):\n"
                            f"        if n % k == 0:\n            return False\n"
                            f"    return True\n\n"
                            f"nombres = [i for i in range({a}, {b} + 1) if _est_premier(i)]",
        "nombres pairs": f"nombres = [i for i in range({a}, {b} + 1) if i % 2 == 0]",
        "nombres impairs": f"nombres = [i for i in range({a}, {b} + 1) if i % 2 == 1]",
    }.get(kind)
    if cond:
        return (cond + "\nprint(f\"Somme des " + kind + f" de {a} à {b} : {{sum(nombres)}}\")\n"
                "print(f\"Nombre d'éléments : {len(nombres)}\")")
    return (f"total = sum({expr} for i in range({a}, {b} + 1))\n"
            f"print(f\"Somme des {kind} de {a} à {b} : {{total}}\")\n"
            f"print(f\"Vérification : {{len(range({a}, {b} + 1))}} termes\")")


def _gen_stats(q):
    if not re.search(r"\b(?:moyenne|m[ée]diane|[ée]cart[- ]type|variance|statistique|"
                     r"mode|minim|maxim|plus grand|plus petit|amplitude)\b", q):
        return None
    seq = _list_after(q)
    if not seq:
        return None
    if len(seq) < 2:
        return None
    data = "[" + ", ".join(f"{v:g}" for v in _clean_series(seq)) + "]"
    return (f"import statistics\nnotes = {data}\n"
            "print('Série :', notes)\n"
            "print('Nombre de valeurs :', len(notes))\n"
            "print('Somme :', sum(notes))\n"
            "print('Moyenne :', round(statistics.mean(notes), 4))\n"
            "print('Médiane :', statistics.median(notes))\n"
            "print('Minimum :', min(notes), '| Maximum :', max(notes))\n"
            "print('Étendue :', max(notes) - min(notes))\n"
            "if len(set(notes)) > 1:\n"
            "    print('Écart-type (échantillon) :', round(statistics.stdev(notes), 4))\n"
            "    print('Variance :', round(statistics.variance(notes), 4))\n"
            "try:\n"
            "    print('Mode :', statistics.mode(notes))\n"
            "except statistics.StatisticsError:\n"
            "    print('Mode : aucune valeur répétée')")


def _gen_factorielle(q):
    m = re.search(r"factorielle\s*(?:de\s*)?(\d+)", norm_numbers(q))
    if not m:
        return None
    n = int(m.group(1))
    if n > 3000:
        return None
    return (f"import math\nn = {n}\n"
            f"print(f'{n}! =', math.factorial(n))\n"
            f"print('Nombre de chiffres :', len(str(math.factorial(n))))")


def _gen_fibonacci(q):
    if not re.search(r"fibonacci|suite de fibo", q):
        return None
    nums = _ints(q)
    n = nums[-1] if nums else 20
    n = min(max(n, 1), 500)
    return (f"a, b = 0, 1\nsuite = []\n"
            f"for _ in range({n}):\n"
            f"    suite.append(a)\n    a, b = b, a + b\n"
            f"print('Les {n} premiers termes de Fibonacci :')\nprint(suite)\n"
            f"print('Somme :', sum(suite))\n"
            f"print('Nombre d\\'or approché :', round(suite[-1] / suite[-2], 10) if len(suite) > 1 else 0)")


def _gen_geometrie(q):
    if not re.search(r"\b(?:aire|p[ée]rim[èe]tre|volume|surface|hypot[ée]nuse|"
                     r"circonf[ée]rence|diagonale)\b", q):
        return None
    vals = _floats(q)
    if not vals:
        return None
    r = vals[0]
    if re.search(r"\bcercle\b|\bdisque\b", q):
        return (f"import math\nr = {r:g}\n"
                "print('Rayon :', r)\n"
                "print('Aire :', round(math.pi * r ** 2, 4))\n"
                "print('Périmètre (circonférence) :', round(2 * math.pi * r, 4))\n"
                "print('Diamètre :', round(2 * r, 4))")
    if re.search(r"\bsph[èe]re\b|\bboule\b", q):
        return (f"import math\nr = {r:g}\n"
                "print('Volume de la sphère :', round(4 / 3 * math.pi * r ** 3, 4))\n"
                "print('Surface :', round(4 * math.pi * r ** 2, 4))")
    if re.search(r"\bcylindre\b", q) and len(vals) >= 2:
        h = vals[1]
        return (f"import math\nr, h = {r:g}, {h:g}\n"
                "print('Volume du cylindre :', round(math.pi * r ** 2 * h, 4))\n"
                "print('Surface latérale :', round(2 * math.pi * r * h, 4))")
    if re.search(r"\btriangle\b", q) and len(vals) >= 2:
        b = vals[1]
        if re.search(r"rectangle", q) or len(vals) >= 2:
            return (f"b, h = {r:g}, {b:g}\n"
                    "print('Aire du triangle :', b * h / 2)\n"
                    f"print('Hypoténuse (si rectangle) :', round((b**2 + h**2) ** 0.5, 4))")
    if re.search(r"\bcarr[ée]\b", q):
        return f"c = {r:g}\nprint('Aire du carré :', c ** 2)\nprint('Périmètre :', 4 * c)\nprint('Diagonale :', round(c * 2 ** 0.5, 4))"
    if re.search(r"\brectangle\b", q) and len(vals) >= 2:
        return f"L, l = {r:g}, {vals[1]:g}\nprint('Aire :', L * l)\nprint('Périmètre :', 2 * (L + l))\nprint('Diagonale :', round((L**2 + l**2) ** 0.5, 4))"
    # défaut : carré de côté r
    return f"c = {r:g}\nprint('Aire :', c ** 2)\nprint('Périmètre :', 4 * c)"


def _gen_probabilite(q):
    if not re.search(r"probabilit|chance[s]? (?:sur|de|que)|\bd[ée]s?\b|\bdé\b|lancers?|"
                     r"pile ou face|\bpi[èe]ce\b|tirage|urnes?", q):
        return None
    # « une chance sur deux d'obtenir… » sans dé ni pièce : on laisse passer
    if not re.search(r"\bd[ée]s?\b|\bpile\b|\bface\b|\bpi[èe]ce\b|lancers?|tirage|urne", q):
        return None
    if re.search(r"\bpile\b|\bface\b|\bpi[èe]ce\b", q) and not re.search(r"\bd[ée]s?\b", q):
        nums = _ints(q)
        n = next((v for v in nums if v >= 2), 10)
        n = min(n, 100000)
        return ("import itertools\n"
                f"n = {n}\n"
                "total = 2 ** n if n <= 20 else None\n"
                "print(f'Nombre de lancers : {n}')\n"
                "print('Probabilité d\\'obtenir pile à chaque lancer : 0.5')\n"
                "print('Probabilité d\\'obtenir au moins un pile :', round(1 - 0.5 ** n, 10))\n"
                "print('Probabilité d\\'obtenir n piles de suite :', round(0.5 ** n, 12))")
    if re.search(r"\bd[ée]s\b|\bdé\b", q):
        nums = _ints(q)
        n = next((v for v in nums if v >= 2), 10)
        n = min(n, 100000)
        return ("import random\n"
                f"n = {n}\n"
                "random.seed(42)\nlancers = [random.randint(1, 6) for _ in range(n)]\n"
                "freq = {f: lancers.count(f) / n for f in range(1, 7)}\n"
                "print(f'{n} lancers simulés')\n"
                "for f, p in freq.items():\n"
                "    print(f'  face {f} : {p:.4f} ({lancers.count(f)} fois)')\n"
                "print('Moyenne :', round(sum(lancers) / n, 4))\n"
                "print('Probabilité théorique par face :', round(1 / 6, 4))")
    return None


def _gen_conversion(q):
    if not re.search(r"\b(?:converti[rs]?|conversion|combien (?:de|d')\s|en (?:km|kilom|m[èe]tres|"
                     r"centim|millim|litres|grammes|kg|kilogrammes|heures|minutes|secondes|"
                     r"jours|degr[ée]s))\b", q):
        return None
    v = _floats(q)
    if not v:
        return None
    val = v[0]
    # températures
    if re.search(r"celsius|degr[ée]s? c\b", q) and re.search(r"fahrenheit|degr[ée]s? f\b", q):
        return (f"c = {val:g}\nprint('Celsius :', c)\nprint('Fahrenheit :', round(c * 9 / 5 + 32, 2))\n"
                "print('Kelvin :', round(c + 273.15, 2))")
    if re.search(r"fahrenheit|degr[ée]s? f\b", q) and not re.search(r"celsius", q):
        return (f"f = {val:g}\nprint('Fahrenheit :', f)\nprint('Celsius :', round((f - 32) * 5 / 9, 2))\n"
                "print('Kelvin :', round((f - 32) * 5 / 9 + 273.15, 2))")
    # durées : l'unité qui suit le nombre est celle de départ
    if re.search(r"\b(?:jours?|heures?|minutes?|secondes?|semaines?|ann[ée]es?|mois|ans?|"
                 r"millisecondes?)\b", q):
        mdep = re.search(r"(\d+(?:[.,]\d+)?)\s*(millisecondes?|secondes?|minutes?|heures?|"
                         r"jours?|semaines?|mois|ann[ée]es?|ans?)", norm_numbers(q))
        if not mdep:
            return None
        val = float(mdep.group(1).replace(",", "."))
        nom_dep = mdep.group(2)
        base = {"milliseconde": 0.001, "seconde": 1, "minute": 60, "heure": 3600,
                "jour": 86400, "semaine": 604800, "mois": 2629800, "annee": 31557600,
                "an": 31557600}
        racine = ("milliseconde" if nom_dep.startswith("milli") else
                  "seconde" if nom_dep.startswith("second") else
                  "minute" if nom_dep.startswith("minute") else
                  "heure" if nom_dep.startswith("heure") else
                  "jour" if nom_dep.startswith("jour") else
                  "semaine" if nom_dep.startswith("semaine") else
                  "mois" if nom_dep.startswith("mois") else "annee")
        return ("UNITES = [('seconde', 1), ('minute', 60), ('heure', 3600), ('jour', 86400),\n"
                "          ('semaine', 604800), ('mois', 2629800), ('an', 31557600)]\n"
                f"valeur = {val:g}\n"
                f"depart = {base[racine]:g}   # 1 {racine} = {base[racine]:g} seconde(s)\n"
                "print(f'{valeur:g} " + nom_dep + " = ')\n"
                "total_secondes = valeur * depart\n"
                "print(f'  {total_secondes:,.6g} seconde(s)')\n"
                "print()\n"
                "for nom, sec in UNITES:\n"
                "    if sec == depart:\n"
                "        continue\n"
                "    print(f'  = {total_secondes / sec:,.6g} {nom}(s)')\n"
                "print()\n"
                "j, reste = divmod(int(total_secondes), 86400)\n"
                "h, reste = divmod(reste, 3600)\n"
                "mi, s_ = divmod(reste, 60)\n"
                "print(f'Soit {j} jour(s) {h} heure(s) {mi} minute(s) {s_} seconde(s)')")

    # longueurs / masses / volumes : table de conversion
    return (f"valeur = {val:g}\n"
            "tables = {\n"
            "  'longueur': {'mm': 0.001, 'cm': 0.01, 'm': 1.0, 'km': 1000.0,\n"
            "               'pouce': 0.0254, 'pied': 0.3048, 'mile': 1609.344},\n"
            "  'masse': {'mg': 1e-6, 'g': 0.001, 'kg': 1.0, 'tonne': 1000.0,\n"
            "            'livre': 0.45359237},\n"
            "  'volume': {'ml': 0.001, 'cl': 0.01, 'litre': 1.0, 'm3': 1000.0,\n"
            "             'gallon': 3.785411784},\n"
            "}\n"
            "print(f'{valeur:g} →')\n"
            "for famille, unite in tables.items():\n"
            "    ref = 'm' if famille == 'longueur' else ('kg' if famille == 'masse' else 'litre')\n"
            "    base = valeur * unite[ref]\n"
            "    ligne = ', '.join(f'{base / f:.4g} {n}' for n, f in unite.items())\n"
            "    print(f'  {famille} : {ligne}')")


def _gen_interets(q):
    if not re.search(r"int[ée]r[eê]ts?|placement|emprunt|capitalis|taux d'int[ée]r[eê]t", q):
        return None
    vals = _floats(q)
    if len(vals) < 2:
        return None
    capital, taux = vals[0], vals[1]
    ans = next((v for v in vals[2:] if v >= 1), 1)
    if taux > 1:
        taux = taux / 100.0
    return (f"capital = {capital:g}\ntaux = {taux:g}\nannees = {ans:g}\n"
            "print(f'Capital : {capital:,.0f} | Taux : {taux:.2%} | Durée : {annees:g} an(s)')\n"
            "print()\n"
            "print('Intérêts simples :')\n"
            "for a in range(1, int(annees) + 1):\n"
            "    interet = capital * taux * a\n"
            "    print(f'  an {a} : intérêts {interet:,.2f} → total {capital + interet:,.2f}')\n"
            "print()\n"
            "print('Intérêts composés :')\n"
            "for a in range(1, int(annees) + 1):\n"
            "    total = capital * (1 + taux) ** a\n"
            "    print(f'  an {a} : total {total:,.2f} (intérêts {total - capital:,.2f})')")


def _gen_pgcd(q):
    if not re.search(r"\bpgcd\b|\bppcm\b|plus grand commun diviseur|plus petit commun multiple", q):
        return None
    nums = _ints(q)
    if len(nums) < 2:
        return None
    a, b = nums[0], nums[1]
    return (f"import math\na, b = {a}, {b}\n"
            "print(f'PGCD({a}, {b}) =', math.gcd(a, b))\n"
            "print(f'PPCM({a}, {b}) =', math.lcm(a, b))\n"
            "print('Vérification : PGCD × PPCM =', math.gcd(a, b) * math.lcm(a, b), '= a × b =', a * b)")


def _gen_table(q):
    if not re.search(r"table de multiplication|tables? de \d+", q):
        return None
    nums = _ints(q)
    n = nums[0] if nums else 7
    return (f"n = {n}\nfor i in range(1, 11):\n"
            f"    print(f'{{n}} x {{i}} = {{n * i}}')")


def _gen_pascal(q):
    if not re.search(r"pascal", q):
        return None
    nums = _ints(q)
    n = min(nums[0] if nums else 10, 30)
    return (f"n = {n}\nligne = [1]\nfor _ in range(n):\n"
            "    print(' '.join(str(x) for x in ligne))\n"
            "    ligne = [1] + [ligne[i] + ligne[i + 1] for i in range(len(ligne) - 1)] + [1]")


def _gen_premiers(q):
    if not re.search(r"nombres? premiers?|premiers? (?:jusqu|inf[ée]rieurs?)", q):
        return None
    if re.search(r"\bsomme\b", q):
        return None
    nums = _ints(q)
    n = min(nums[0] if nums else 100, 200000)
    return (f"n = {n}\ncrible = [True] * (n + 1)\ncrible[0] = crible[1] = False\n"
            "for i in range(2, int(n ** 0.5) + 1):\n"
            "    if crible[i]:\n"
            "        for j in range(i * i, n + 1, i):\n"
            "            crible[j] = False\n"
            "premiers = [i for i, ok in enumerate(crible) if ok]\n"
            "print(f'{len(premiers)} nombres premiers jusqu\\'à {n}')\n"
            "print('Les 20 premiers :', premiers[:20])\n"
            "print('Le plus grand :', premiers[-1])")


GENERATORS = [
    _gen_somme, _gen_stats, _gen_factorielle, _gen_fibonacci, _gen_geometrie,
    _gen_probabilite, _gen_conversion, _gen_interets, _gen_pgcd, _gen_table,
    _gen_pascal, _gen_premiers,
]


# ---------------------------------------------------------------------------
# Traducteur d'expressions
# ---------------------------------------------------------------------------
def _wrap_functions(text):
    """« racine carrée de 144 » → « (144**0.5) » ; « factorielle de 10 » → sa valeur."""
    t = text
    t = re.sub(r"racine\s+carr[ée]e\s+(?:de\s+)?(\d+(?:\.\d+)?)", r"(\1**0.5)", t, flags=re.I)
    t = re.sub(r"racine\s+cubique\s+(?:de\s+)?(\d+(?:\.\d+)?)", r"(\1**(1/3))", t, flags=re.I)
    def _fact(m):
        try:
            return str(math.factorial(int(float(m.group(1)))))
        except Exception:
            return m.group(0)
    t = re.sub(r"factorielle\s+(?:de\s+)?(\d+)", _fact, t, flags=re.I)
    t = re.sub(r"\bcosinus\s+(?:de\s+)?(\d+(?:\.\d+)?)", r"math.cos(\1)", t, flags=re.I)
    t = re.sub(r"\bsinus\s+(?:de\s+)?(\d+(?:\.\d+)?)", r"math.sin(\1)", t, flags=re.I)
    t = re.sub(r"\blogarithme\s+(?:n[ée]p[ée]rien\s+)?(?:de\s+)?(\d+(?:\.\d+)?)",
               r"math.log(\1)", t, flags=re.I)
    return t


WORDS_TO_CODE = [
    (r"\bracine\s+carr[ée]e\s+(?:de\s+)?", "math.sqrt("),
    (r"\bracine\s+cubique\s+(?:de\s+)?", "("),
    (r"\bcosinus\b|\bcos\b", "math.cos"),
    (r"\bsinus\b|\bsin\b", "math.sin"),
    (r"\btangente\b", "math.tan"),
    (r"\blogarithme\s+(?:n[ée]p[ée]rien\s+)?(?:de\s+)?|\blog\b", "math.log"),
    (r"\bexponentielle\s+(?:de\s+)?", "math.exp"),
    (r"\bfactorielle\s+(?:de\s+)?(\d+)", r"math.factorial(\1)"),
    (r"\b(?:au\s+carr[ée]|carr[ée])\b", "** 2"),
    (r"\bau\s+cube\b", "** 3"),
    (r"\bpuissance\s+", "** "),
    (r"\bfois\b|multipli[ée]e?s?\s+par", "*"),
    (r"\bdivis[ée]e?s?\s+par\b|\bsur\b", "/"),
    (r"\bplus\b", "+"),
    (r"\bmoins\b", "-"),
    (r"\bmodulo\b|\bmod\b", "%"),
    (r"(\d)\s*%", r"\1/100"),
    (r",", "."),
    (r"\?", ""),
]


def expression_code(question):
    """Traduit « 2 puissance 10 plus racine de 144 » en instructions Python."""
    q = norm_numbers(question)
    q = re.sub(r"^[^0-9(]*\b(?:calcule[rz]?|calcul|combien\s+font|combien\s+fait|"
               r"r[ée]sous|r[ée]sultat\s+de|dis[- ]moi)\b\s*", "", q, flags=re.I)
    expr = _wrap_functions(q)
    for pat, rep in WORDS_TO_CODE:
        expr = re.sub(pat, rep, expr, flags=re.I)
    expr = re.sub(r"[^0-9a-zA-Z_+\-*/%().,\s]", " ", expr)
    expr = re.sub(r"\s+", " ", expr).strip()
    # on ne garde que la partie calculable si elle existe
    m = re.search(r"[\d(][\d\s.+\-*/%()a-zA-Z_]*", expr)
    if not m:
        return None
    cand = m.group(0).strip()
    if not re.search(r"[+\-*/%]|\*\*|math\.", cand):
        return None
    if cand.count("(") != cand.count(")"):
        return None
    try:
        ast.parse(cand, mode="eval")
    except SyntaxError:
        return None
    return ("import math\n"
            f"resultat = {cand}\n"
            "print('Expression :', " + repr(cand) + ")\n"
            "print('Résultat :', resultat)\n"
            "print('Résultat arrondi :', round(resultat, 6))")


# ---------------------------------------------------------------------------
# Point d'entrée
# ---------------------------------------------------------------------------
def write_code(question):
    """Écrit un programme Python pour répondre à la question (ou None)."""
    q = " " + (question or "").lower().strip() + " "
    for gen in GENERATORS:
        try:
            code = gen(q)
        except Exception:
            code = None
        if code:
            return {"code": code, "famille": gen.__name__.replace("_gen_", "")}
    code = expression_code(question)
    if code:
        return {"code": code, "famille": "expression"}
    if re.search(r"```", question or "") or re.search(r"\b(?:def |for |while |print\()",
                                                     question or ""):
        # l'utilisateur a collé du code : on l'exécute tel quel
        raw = re.sub(r"```(?:python)?|```", "", question).strip()
        return {"code": raw, "famille": "collé"}
    return None


def _fix(code, error):
    """Tentative de correction automatique (sans modèle de langage)."""
    err_last = (error or "").strip().splitlines()[-1] if (error or "").strip() else ""
    fixed = code
    # NameError / ImportError : ajouter l'import qui manque
    m = re.search(r"NameError: name '(\w+)' is not defined", error or "")
    if m:
        name = m.group(1)
        if name in {"sqrt", "pi", "e", "log", "sin", "cos", "tan", "floor", "ceil",
                    "factorial", "gcd", "exp", "pow", "fabs"}:
            fixed = "import math\n" + fixed
        elif name in {"statistics"}:
            fixed = "import statistics\n" + fixed
        elif name in {"random"}:
            fixed = "import random\n" + fixed
    m = re.search(r"NameError: name 'math' is not defined", error or "")
    if m:
        fixed = "import math\n" + fixed
    # IndexError / ZeroDivisionError : on protège et on affiche l'erreur
    if "IndexError" in (error or "") and "try:" not in fixed:
        lines = fixed.splitlines()
        fixed = "\n".join("    " + ln for ln in lines)
        fixed = "try:\n" + fixed + \
            "\nexcept IndexError:\n    print('Indice hors limites : la liste est plus courte que prévu')"
    if "ZeroDivisionError" in (error or ""):
        fixed = fixed + "\nprint('Division par zéro : vérifiez le diviseur')"
    if "SyntaxError" in (error or "") and err_last:
        # erreur de syntaxe : on ne devine pas, on s'arrête
        return None
    return fixed if fixed.strip() != code.strip() else None


def answer_with_code(question, timeout=8.0):
    """
    Écrit puis exécute le programme. Renvoie dict(ok, reply, code, stdout, essais).
    """
    plan = write_code(question)
    if not plan:
        return {"ok": False, "reply": None, "code": None, "essais": 0}

    res = python_sandbox.run_with_retry(plan["code"], fixer=_fix, timeout=timeout)
    # On ne garde de l'échec que la dernière ligne (lisible)
    if res["ok"] and res["stdout"].strip():
        return {"ok": True, "reply": res["stdout"].strip(), "code": plan["code"],
                "famille": plan["famille"], "essais": res["essais"],
                "elapsed": res["elapsed"]}
    err = res["stderr"].strip().splitlines()
    short = err[-1] if err else "échec inconnu"
    return {"ok": False, "reply": None, "code": plan["code"], "famille": plan["famille"],
            "erreur": short, "essais": res["essais"], "stdout": res["stdout"]}


def looks_like_code_question(message):
    return python_sandbox.looks_like_sandbox_task(message) or bool(
        re.search(r"\b(?:moyenne|m[ée]diane|[ée]cart[- ]type)\b.*\d", message or "", re.I))

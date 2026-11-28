# -*- coding: utf-8 -*-
"""
Bac à sable Python (Code Interpreter).

L'IA écrit un petit programme, l'exécute dans un sous-processus isolé, lit
le résultat et recommence si le programme a planté. Elle peut ainsi calculer
exactement au lieu de deviner : maths, statistiques, suites, géométrie,
conversions, traitement de données…

Sécurité : sous-processus séparé, délai maximum strict, mémoire plafonnée
quand le système le permet, répertoire de travail temporaire jeté après coup,
et analyse statique du code pour refuser ce qui touche au système
(open(..., "w"), os.system, subprocess, socket, eval, exec…).
"""

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

TIMEOUT = 8.0          # secondes maximum par exécution
MAX_OUTPUT = 4000      # caractères de sortie conservés
MAX_ATTEMPTS = 3       # essais d'auto-correction

# Modules utilisables dans le bac à sable (imports refusés sinon)
ALLOWED_MODULES = {
    "math", "statistics", "random", "decimal", "fractions", "itertools",
    "functools", "collections", "datetime", "json", "re", "cmath", "operator",
    "heapq", "bisect", "string", "textwrap", "unicodedata", "calendar",
}

# Appels toujours refusés, même sans import
FORBIDDEN_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "input", "globals",
    "locals", "vars", "getattr", "setattr", "delattr", "breakpoint",
    "memoryview", "exit", "quit", "help",
}

FORBIDDEN_ATTRS = {
    "system", "popen", "spawn", "fork", "execv", "execve", "remove", "unlink",
    "rmdir", "removedirs", "mkdir", "makedirs", "chdir", "chmod", "kill",
    "socket", "connect", "urlopen", "write_text", "write_bytes", "unlink",
}

def _last_expr(code):
    """Vrai si le programme finit par une expression (résultat à afficher)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    return bool(tree.body) and isinstance(tree.body[-1], ast.Expr)


class SandboxError(Exception):
    pass


# ---------------------------------------------------------------------------
# Analyse statique : on refuse avant même d'exécuter
# ---------------------------------------------------------------------------
def check_code(code):
    """Renvoie une liste de problèmes (vide = code acceptable)."""
    problems = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [f"Erreur de syntaxe ligne {e.lineno} : {e.msg}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                if root not in ALLOWED_MODULES:
                    problems.append(f"import interdit : {a.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in ALLOWED_MODULES:
                problems.append(f"import interdit : {node.module}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            problems.append(f"appel interdit : {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
            problems.append(f"accès interdit : .{node.attr}")
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in FORBIDDEN_NAMES:
                problems.append(f"appel interdit : {f.id}()")
    # dédoublonne en gardant l'ordre
    seen, out = set(), []
    for p in problems:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


# ---------------------------------------------------------------------------
# Exécution
# ---------------------------------------------------------------------------
def _limits(timeout):
    """Plafonne mémoire et taille des fichiers écrits (POSIX uniquement)."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (int(timeout) + 2, int(timeout) + 2))
    except Exception:
        pass


def run(code, timeout=TIMEOUT, allow_net=False):
    """Exécute du code Python isolé → dict(ok, stdout, stderr, elapsed)."""
    import time
    code = (code or "").strip()
    if not code:
        return {"ok": False, "stdout": "", "stderr": "code vide", "elapsed": 0.0}

    if not allow_net:
        problems = check_code(code)
        if problems:
            return {"ok": False, "stdout": "", "elapsed": 0.0,
                    "stderr": "Code refusé par le bac à sable : " + " ; ".join(problems[:4])}

    workdir = tempfile.mkdtemp(prefix="monia_sandbox_")
    script = os.path.join(workdir, "programme.py")
    try:
        with open(script, "w", encoding="utf-8") as f:
            f.write("# ---- programme écrit par l'IA ----\n")
            if not re.search(r"\bprint\s*\(", code) and _last_expr(code):
                tree = ast.parse(code)
                last = tree.body[-1]
                before = ast.unparse(ast.Module(body=tree.body[:-1], type_ignores=[]))
                if before.strip():
                    f.write(before + "\n")
                f.write("_monia_last = " + ast.unparse(last.value) + "\n")
                f.write("print(_monia_last)\n")
            else:
                f.write(code)
            f.write("\n")

        env = {
            "PATH": os.environ.get("PATH", ""),
            "LANG": "fr_FR.UTF-8",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONHASHSEED": "0",
            "HOME": workdir,
            "TMPDIR": workdir,
        }
        t0 = time.time()
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-S", script],
                cwd=workdir, env=env, capture_output=True, text=True,
                timeout=timeout, preexec_fn=lambda: _limits(timeout),
            )
            out = (proc.stdout or "")[:MAX_OUTPUT]
            err = (proc.stderr or "")[:MAX_OUTPUT]
            ok = proc.returncode == 0
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or "")[:MAX_OUTPUT] if isinstance(e.stdout, str) else ""
            err = f"Délai dépassé : le programme a été arrêté après {timeout:.0f} s (boucle infinie ?)"
            ok = False
        except Exception as e:                                   # pragma: no cover
            out, err, ok = "", f"{type(e).__name__} : {e}", False
        return {"ok": ok, "stdout": out.rstrip(), "stderr": err.rstrip(),
                "elapsed": round(time.time() - t0, 3), "code": code}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def run_with_retry(code, fixer=None, attempts=MAX_ATTEMPTS, timeout=TIMEOUT):
    """
    Exécute, et si ça plante demande une correction (fixer(code, erreur) -> code).
    Renvoie l'historique des essais + le dernier résultat.
    """
    history = []
    current = code
    for i in range(max(1, attempts)):
        res = run(current, timeout=timeout)
        history.append({"essai": i + 1, "code": current, "ok": res["ok"],
                        "stdout": res["stdout"], "stderr": res["stderr"],
                        "elapsed": res["elapsed"]})
        if res["ok"]:
            break
        if not fixer or i == attempts - 1:
            break
        try:
            fixed = fixer(current, res["stderr"])
        except Exception:
            fixed = None
        if not fixed or fixed.strip() == current.strip():
            break
        current = fixed
    last = history[-1] if history else {"ok": False, "stdout": "", "stderr": "aucun essai"}
    return {"ok": last["ok"], "stdout": last["stdout"], "stderr": last["stderr"],
            "elapsed": last.get("elapsed", 0), "essais": len(history), "history": history}


# ---------------------------------------------------------------------------
# Vérifications rapides : savoir si une question mérite le bac à sable
# ---------------------------------------------------------------------------
CODE_HINT_RE = re.compile(
    r"\b(?:programme|script|code python|bac à sable|code interpreter|"
    r"simule[rz]?|simulation|algorithme|boucle|récursi|recursi|"
    r"calcule[rz]?|calcul|résous|resous|résoudre|resoudre|"
    r"statistique|moyenne|médiane|mediane|écart[- ]type|ecart[- ]type|variance|"
    r"probabilité|probabilite|factorielle|premiers?|nombre d'or|"
    r"converti[rs]?|conversion|combien de (?:secondes|minutes|heures|jours)|"
    r"intérêts?|interets?|pourcentage|suite|matrice|pgcd|ppcm|"
    r"aire|périmètre|perimetre|volume|hypoténuse|hypotenuse|"
    r"table de multiplication|triangle de pascal|fibonacci)\b", re.I)


def looks_like_sandbox_task(message):
    m = (message or "").strip()
    if not m or len(m) > 500:
        return False
    if "```" in m or re.search(r"\b(?:def |for |while |print\()", m):
        return True
    return bool(CODE_HINT_RE.search(m))

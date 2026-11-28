# -*- coding: utf-8 -*-
"""
Pont vers un grand modèle de langage (le « vrai cerveau »).

L'IA locale (réseau de neurones + base de connaissances + outils) reste le
socle : elle répond en quelques millisecondes, sans réseau, et garde tout en
mémoire. Mais pour parler vraiment — expliquer, rédiger, raisonner — il faut
un grand modèle.

Ce module permet de brancher, au choix :

  • DeepSeek        (API, très économique — c'est le cerveau de DeepSeek)
  • OpenAI          (gpt-4o-mini…)
  • Groq            (offre gratuite, très rapide)
  • OpenRouter      (donne accès à DeepSeek et beaucoup d'autres)
  • Mistral
  • Ollama          (100 % local et gratuit, aucun compte, tourne sur le PC)

Aucune clé n'est obligatoire pour que l'application démarre : si rien n'est
configuré, l'IA locale répond exactement comme avant.
"""

import json
import os
import urllib.error
import urllib.request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "data", "llm.json")

USER_AGENT = "MonIA/1.0"

# ---------------------------------------------------------------------------
# Fournisseurs connus
# ---------------------------------------------------------------------------
PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek (API)", "style": "openai",
        "base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat",
        "needs_key": True, "url_cle": "https://platform.deepseek.com/api_keys",
        "note": "Le cerveau de DeepSeek. Quelques centimes pour des centaines de messages.",
    },
    "groq": {
        "label": "Groq (gratuit)", "style": "openai",
        "base_url": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile",
        "needs_key": True, "url_cle": "https://console.groq.com/keys",
        "note": "Offre gratuite, réponses très rapides. Idéal pour commencer sans payer.",
    },
    "openai": {
        "label": "OpenAI", "style": "openai",
        "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
        "needs_key": True, "url_cle": "https://platform.openai.com/api-keys",
        "note": "gpt-4o-mini est bon marché et très polyvalent.",
    },
    "openrouter": {
        "label": "OpenRouter", "style": "openai",
        "base_url": "https://openrouter.ai/api/v1", "model": "deepseek/deepseek-chat",
        "needs_key": True, "url_cle": "https://openrouter.ai/keys",
        "note": "Une seule clé pour des dizaines de modèles (dont DeepSeek).",
    },
    "mistral": {
        "label": "Mistral AI", "style": "openai",
        "base_url": "https://api.mistral.ai/v1", "model": "mistral-small-latest",
        "needs_key": True, "url_cle": "https://console.mistral.ai/api-keys",
        "note": "Modèle français, bon en rédaction.",
    },
    "ollama": {
        "label": "Ollama (local, gratuit)", "style": "ollama",
        "base_url": "http://localhost:11434", "model": "qwen2.5:3b",
        "needs_key": False, "url_cle": "https://ollama.com/download",
        "note": "Tourne sur votre PC, sans compte ni facture. Nécessite 8 Go de RAM.",
    },
    "custom": {
        "label": "Autre (compatible OpenAI)", "style": "openai",
        "base_url": "", "model": "", "needs_key": True, "url_cle": "",
        "note": "Tout service compatible OpenAI (LM Studio, vLLM, etc.).",
    },
}

DEFAULT_CONFIG = {
    "enabled": False,
    "provider": "deepseek",
    "api_key": "",
    "model": "",
    "base_url": "",
    "temperature": 0.7,
    "max_tokens": 900,
    "timeout": 60,
    "personnalite": (
        "Tu es une assistante IA francophone, chaleureuse et précise, qui vit dans "
        "l'ordinateur de son utilisateur (Korhogo, Côte d'Ivoire). Tu réponds en "
        "français, de façon claire et concise, avec des exemples concrets quand c'est "
        "utile. Tu ne prétends jamais avoir fait une action que tu n'as pas faite. "
        "Si tu ne sais pas, tu le dis simplement."
    ),
}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f) or {}
        if isinstance(saved, dict):
            cfg.update({k: v for k, v in saved.items() if k in DEFAULT_CONFIG})
    except Exception:
        pass
    # variables d'environnement prioritaires (pratique pour un serveur)
    env_key = os.environ.get("MON_IA_LLM_KEY") or os.environ.get("DEEPSEEK_API_KEY") \
        or os.environ.get("OPENAI_API_KEY")
    if env_key and not cfg.get("api_key"):
        cfg["api_key"] = env_key
        cfg["enabled"] = True
    if os.environ.get("MON_IA_LLM_PROVIDER"):
        cfg["provider"] = os.environ["MON_IA_LLM_PROVIDER"]
        cfg["enabled"] = True
    if os.environ.get("MON_IA_LLM_MODEL"):
        cfg["model"] = os.environ["MON_IA_LLM_MODEL"]
    if os.environ.get("MON_IA_LLM_BASE"):
        cfg["base_url"] = os.environ["MON_IA_LLM_BASE"]
        cfg["enabled"] = True
    return cfg


def save_config(cfg):
    keep = {k: cfg.get(k, DEFAULT_CONFIG[k]) for k in DEFAULT_CONFIG}
    try:
        os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def provider_of(cfg=None):
    cfg = cfg or load_config()
    name = (cfg.get("provider") or "deepseek").lower()
    p = dict(PROVIDERS.get(name, PROVIDERS["custom"]))
    p["name"] = name
    if cfg.get("base_url"):
        p["base_url"] = cfg["base_url"].rstrip("/")
    if cfg.get("model"):
        p["model"] = cfg["model"]
    return p


def is_enabled(cfg=None):
    cfg = cfg or load_config()
    if not cfg.get("enabled"):
        return False
    p = provider_of(cfg)
    if p.get("needs_key"):
        return bool(cfg.get("api_key"))
    return bool(p.get("base_url"))


# ---------------------------------------------------------------------------
# Appels HTTP
# ---------------------------------------------------------------------------
def _post_json(url, payload, headers, timeout):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _get_json(url, headers, timeout=6):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _openai_chat(cfg, p, messages, timeout):
    url = p["base_url"].rstrip("/") + "/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + (cfg.get("api_key") or ""),
        "User-Agent": USER_AGENT,
    }
    if p["name"] == "openrouter":
        headers["HTTP-Referer"] = "http://localhost:8765"
        headers["X-Title"] = "Mon IA"
    payload = {
        "model": p.get("model") or "gpt-4o-mini",
        "messages": messages,
        "temperature": float(cfg.get("temperature", 0.7)),
        "max_tokens": int(cfg.get("max_tokens", 900)),
        "stream": False,
    }
    data = _post_json(url, payload, headers, timeout)
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("réponse vide du modèle")
    msg = choices[0].get("message") or {}
    text = (msg.get("content") or "").strip()
    usage = data.get("usage") or {}
    return text, usage


def _ollama_chat(cfg, p, messages, timeout):
    url = p["base_url"].rstrip("/") + "/api/chat"
    # Ollama n'accepte pas le message système séparé de la même façon : on le garde
    payload = {
        "model": p.get("model") or "qwen2.5:3b",
        "messages": messages,
        "stream": False,
        "options": {"temperature": float(cfg.get("temperature", 0.7)),
                    "num_predict": int(cfg.get("max_tokens", 900))},
    }
    data = _post_json(url, payload, {"Content-Type": "application/json"}, timeout)
    text = ((data.get("message") or {}).get("content") or "").strip()
    return text, {}


# ---------------------------------------------------------------------------
# Conversation
# ---------------------------------------------------------------------------
def chat(messages, cfg=None, timeout=None):
    """
    Envoie une conversation au grand modèle.
    Renvoie dict(ok, reply, provider, model, usage, error).
    """
    cfg = cfg or load_config()
    if not cfg.get("enabled"):
        return {"ok": False, "error": "grand modèle non activé"}
    p = provider_of(cfg)
    if p.get("needs_key") and not cfg.get("api_key"):
        return {"ok": False, "error": "clé d'API manquante"}
    if p.get("style") == "ollama" and not p.get("base_url"):
        return {"ok": False, "error": "adresse Ollama manquante"}

    t = float(timeout or cfg.get("timeout") or 60)
    try:
        if p.get("style") == "ollama":
            text, usage = _ollama_chat(cfg, p, messages, t)
        else:
            text, usage = _openai_chat(cfg, p, messages, t)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        hints = {401: "clé invalide ou expirée", 402: "crédit épuisé sur ce compte",
                 403: "accès refusé (clé sans permission)",
                 404: "modèle inconnu — vérifiez le nom du modèle",
                 429: "trop de requêtes ou quota atteint", 500: "panne du service",
                 503: "service indisponible"}
        why = hints.get(e.code, f"erreur HTTP {e.code}")
        return {"ok": False, "error": f"{why} ({p['label']})", "detail": detail}
    except urllib.error.URLError as e:
        raison = str(getattr(e, "reason", e))
        if p.get("style") == "ollama":
            return {"ok": False,
                    "error": "Ollama ne répond pas sur " + (p.get("base_url") or "") +
                             " — est-il lancé ?",
                    "detail": raison}
        return {"ok": False, "error": f"pas de connexion à {p['label']} ({raison})"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__} : {e}"}

    if not text:
        return {"ok": False, "error": "le modèle a renvoyé une réponse vide"}
    return {"ok": True, "reply": text, "provider": p["label"],
            "model": p.get("model"), "usage": usage}


def build_messages(question, history=None, cfg=None):
    """Assemble le contexte : personnalité + derniers échanges + question."""
    cfg = cfg or load_config()
    msgs = [{"role": "system", "content": cfg.get("personnalite") or DEFAULT_CONFIG["personnalite"]}]
    for role, text, *_ in (history or [])[-12:]:
        if not text:
            continue
        msgs.append({"role": "user" if role == "user" else "assistant",
                     "content": str(text)[:2000]})
    msgs.append({"role": "user", "content": question})
    return msgs


def test(cfg=None):
    """Test de connexion : un petit message et on regarde la réponse."""
    return chat([{"role": "user", "content": "Réponds simplement : OK"}],
                cfg=cfg, timeout=25)


def status(cfg=None):
    cfg = cfg or load_config()
    p = provider_of(cfg)
    return {
        "actif": bool(is_enabled(cfg)),
        "fournisseur": p["label"],
        "provider": p.get("name"),
        "modele": p.get("model"),
        "cle_presente": bool(cfg.get("api_key")),
        "adresse": p.get("base_url"),
        "note": p.get("note"),
    }

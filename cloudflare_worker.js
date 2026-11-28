// Passerelle Cloudflare → votre IA
// Adresse publique permanente : mon-ia.mon-ia-ai.workers.dev
//
// Le Worker essaie plusieurs backends dans l'ordre. Si aucun ne répond,
// il affiche une page d'explication claire (jamais une erreur Cloudflare 1033).
//
// Pour brancher un hébergement permanent, il suffit d'ajouter son adresse
// dans BACKENDS, en premier.

const BACKENDS = [
  "https://junior-monitoring-fitted-additionally.trycloudflare.com",  // réparé par le gardien
  // "https://mon-ia-xxxx.onrender.com",  // adresse permanente si un jour tu en as une
];

const PAGE_PANNE = `<!doctype html>
<html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mon IA — serveur en veille</title>
<body style="margin:0;font-family:system-ui,-apple-system,sans-serif;background:#15161a;
             color:#e8e8ea;display:flex;min-height:100vh;align-items:center;justify-content:center">
<div style="max-width:540px;padding:32px;line-height:1.65">
  <div style="font-size:40px">🤖</div>
  <h1 style="font-size:21px;margin:12px 0 8px">Mon IA — momentanément injoignable</h1>
  <p style="opacity:.8">L'adresse Cloudflare fonctionne, mais le serveur Python qui
     fait tourner l'IA ne répond pas pour l'instant.</p>
  <p style="opacity:.65;font-size:14px">Ce n'est pas une erreur de votre part :
     le lien vers le serveur a expiré ou l'ordinateur est éteint.</p>
  <p style="margin-top:22px;font-size:14px">
    <a href="/" style="display:inline-block;padding:11px 18px;border-radius:10px;
       background:#2f6df6;color:#fff;text-decoration:none;font-weight:600">Réessayer</a>
  </p>
  <p style="opacity:.5;font-size:12.5px;margin-top:26px">
     Adresse permanente : mon-ia.mon-ia-ai.workers.dev
  </p>
</div></body></html>`;

function pagePanne() {
  return new Response(PAGE_PANNE, {
    status: 503,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
      "retry-after": "30",
      "x-served-by": "cloudflare-worker",
    },
  });
}

function estPageErreur(resp) {
  const ct = resp.headers.get("content-type") || "";
  if (!ct.includes("text/html")) return false;
  if (resp.status >= 500) return true;
  return (resp.headers.get("server") || "").toLowerCase().includes("cloudflare") &&
         resp.status >= 500;
}

async function relay(base, request, url) {
  const target = base.replace(/\/+$/, "") + url.pathname + url.search;
  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.delete("cf-connecting-ip");
  headers.delete("cf-ray");
  headers.delete("x-forwarded-proto");
  headers.delete("cf-visitor");

  const init = { method: request.method, headers, redirect: "manual" };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = await request.arrayBuffer();
  }
  const resp = await fetch(target, init);
  const out = new Headers(resp.headers);
  out.delete("content-encoding");
  out.delete("content-length");
  out.delete("transfer-encoding");
  out.set("x-served-by", "cloudflare-worker");
  return new Response(resp.body, { status: resp.status, headers: out });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const list = (env && env.BACKENDS) ? env.BACKENDS.split(",").map(s => s.trim()).filter(Boolean) : BACKENDS;

    let lastErr = null;
    for (const base of list) {
      try {
        const resp = await relay(base, request, url);
        // 530 / 502 renvoyés par Cloudflare au lieu de votre serveur :
        // on ne montre jamais la page d'erreur anglaise à l'utilisateur.
        if (estPageErreur(resp) && !url.pathname.startsWith("/api/")) {
          lastErr = new Error("backend en panne (HTTP " + resp.status + ")");
          continue;
        }
        return resp;
      } catch (e) {
        lastErr = e;
      }
    }
    // Aucun backend joignable : page claire, pas d'erreur 1033
    console.log("tous les backends injoignables", lastErr && lastErr.message);
    return pagePanne();
  },
};

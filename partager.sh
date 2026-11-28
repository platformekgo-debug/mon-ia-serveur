#!/usr/bin/env bash
# Partage de l'IA via un tunnel Cloudflare (Linux / macOS)
set -u
CODE=$(head -c 4 /dev/urandom | od -An -tx1 | tr -d ' \n')
PORT=${PORT:-8765}
cd "$(dirname "$0")"

echo "Code d'accès de cette session : $CODE"
MON_IA_CODE="$CODE" MON_IA_NOBROWSER=1 python3 server.py > data/server.log 2>&1 &
SRV=$!
sleep 6

CF=./cloudflared
if [ ! -x "$CF" ]; then
  echo "Téléchargement de cloudflared…"
  case "$(uname -m)" in
    arm64|aarch64) ARCH=arm64 ;;
    *) ARCH=amd64 ;;
  esac
  curl -fsSL -o "$CF" "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$ARCH" \
    && chmod +x "$CF" || { echo "Échec du téléchargement"; kill $SRV; exit 1; }
fi

echo "Cherchez la ligne https://xxxx.trycloudflare.com ci-dessous"
echo "Puis ouvrez  https://xxxx.trycloudflare.com/?c=$CODE"
"$CF" tunnel --url "http://localhost:$PORT"
kill $SRV 2>/dev/null

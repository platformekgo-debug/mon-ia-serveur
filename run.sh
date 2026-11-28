#!/usr/bin/env bash
# Démarre l'IA sous surveillance (relance automatique en cas d'arrêt).
cd "$(dirname "$0")"
exec python3 -u superviseur.py

#!/usr/bin/env bash
# scripts/upload.sh <file> <space> [title]
curl -X POST -H @${RAGMOSS_AUTH_HEADER_FILE:-$HOME/.config/ragmoss/auth_header} \
  -F "file=@$1" -F "space=$2" -F "title=${3:-}" \
  "${RAGMOSS_UPLOAD_URL:-http://127.0.0.1:8765/upload}"

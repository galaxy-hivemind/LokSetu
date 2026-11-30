#!/usr/bin/env bash
# Publishes the API to a Hugging Face Space (creates it if needed).
#   HF_TOKEN=hf_xxx HF_USER=you ./deploy/huggingface/publish.sh [space-name]
# The token needs "write" access. It is used once and is not stored in the repo.
set -euo pipefail
: "${HF_TOKEN:?set HF_TOKEN to a Hugging Face write token}"
: "${HF_USER:?set HF_USER to your Hugging Face username}"
NAME="${1:-loksetu-api}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# Create the Space (ignore "already exists").
curl -fsS -X POST https://huggingface.co/api/repos/create \
  -H "Authorization: Bearer $HF_TOKEN" -H "Content-Type: application/json" \
  -d "{\"type\":\"space\",\"sdk\":\"docker\",\"name\":\"$NAME\",\"private\":false}" >/dev/null || true

git clone -q "https://$HF_USER:$HF_TOKEN@huggingface.co/spaces/$HF_USER/$NAME" "$WORK/space"
cd "$WORK/space"
git remote set-url origin "https://huggingface.co/spaces/$HF_USER/$NAME"   # drop the token from the clone
find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp "$ROOT/deploy/huggingface/Dockerfile" "$ROOT/deploy/huggingface/README.md" .
rsync -a --exclude '.venv' --exclude '__pycache__' --exclude '.pytest_cache' --exclude '.ruff_cache' \
  --exclude '*.db' --exclude '.env' "$ROOT/backend/" backend/
rsync -a "$ROOT/data/" data/
git add -A
git -c user.name=loksetu -c user.email=loksetu@users.noreply.huggingface.co commit -q -m "Deploy LokSetu API" || { echo "Nothing to publish"; exit 0; }
git push -q "https://$HF_USER:$HF_TOKEN@huggingface.co/spaces/$HF_USER/$NAME" HEAD:main
echo "Published: https://huggingface.co/spaces/$HF_USER/$NAME"
echo "API address: https://$(echo "$HF_USER-$NAME" | tr '[:upper:]_' '[:lower:]-').hf.space"

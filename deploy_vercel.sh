#!/usr/bin/env bash
# Đẩy dashboard lên Vercel (production). Chạy sau khi đã `vercel login`.
#   bash deploy_vercel.sh          # dựng lại vercel/index.html từ index.html rồi deploy
# Lần đầu: tạo project "dashboard-doanh-thu-dvs" và đặt DASH_USER / DASH_PASS từ file .vercel_credentials.
set -euo pipefail
cd "$(dirname "$0")"
# vercel CLI cần Node >= 18; shell mặc định có thể đang dùng Node cũ
[ -d "$HOME/.nvm/versions/node/v18.17.0/bin" ] && export PATH="$HOME/.nvm/versions/node/v18.17.0/bin:$PATH"
python3 build_vercel.py
cd vercel
if [ ! -f .vercel/project.json ]; then
  vercel link --yes --project dashboard-doanh-thu-dvs
  set -a; . ../.vercel_credentials; set +a
  for k in DASH_USER DASH_PASS; do
    vercel env rm "$k" production --yes >/dev/null 2>&1 || true
    printf '%s' "${!k}" | vercel env add "$k" production
  done
fi
vercel deploy --prod --yes

#!/usr/bin/env bash
# Invoked on the EC2 host from the exact source archive approved by CI.
set -euo pipefail
cd "$(dirname "$0")/.."
sha=${1:?Missing commit SHA}
[[ "$sha" =~ ^[0-9a-f]{40}$ ]]
proxy="$HOME/.docintel-proxy"
env_file="$HOME/Financial_Doc/backend/.env"
if [[ ! -r "$env_file" ]]; then
  echo "Cannot read ~/Financial_Doc/backend/.env as the deployment user." >&2
  exit 1
fi
if [[ ! -f "$proxy/upstream.caddy" || ! -f "$proxy/Caddyfile" ]]; then
  echo "Missing Caddy configuration in ~/.docintel-proxy. Complete deploy/enable-https.sh on EC2 before deploying (see deploy/README.md)." >&2
  exit 1
fi
exec 9>"$proxy/deploy.lock"
flock -n 9 || { echo "Deployment already running" >&2; exit 1; }
if ! domain=$(docker exec docintel-proxy printenv API_DOMAIN) || [[ -z "$domain" ]]; then
  echo "Cannot read API_DOMAIN from docintel-proxy. Check the running Caddy container before retrying." >&2
  exit 1
fi
source deploy/proxy-config.sh
config=$(proxy_config "$domain")
case "$(cat "$proxy/upstream.caddy")" in
  "reverse_proxy 127.0.0.1:8000") old=docintel-api; port=18001 ;;
  "reverse_proxy 127.0.0.1:18001") old=docintel-api-18001; port=18002 ;;
  "reverse_proxy 127.0.0.1:18002") old=docintel-api-18002; port=18001 ;;
  *) echo "Unknown proxy target. Aborting." >&2; exit 1 ;;
esac
candidate=docintel-api-$port
image=docintel-backend:$sha
docker build -t "$image" ./backend
cp "$proxy/upstream.caddy" "$proxy/previous.upstream"
cp "$proxy/Caddyfile" "$proxy/previous.config"

reload() {
  docker exec docintel-proxy caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
}
ready() {
  local url=$1
  shift
  for _ in {1..12}; do
    if curl -fsS --max-time 12 "$@" "$url" | grep -Eq '"database"[[:space:]]*:[[:space:]]*"connected"'; then
      return 0
    fi
    sleep 2
  done
  return 1
}
switched=0
rollback() {
  local result=$?
  trap - EXIT
  if (( switched )); then
    cp "$proxy/previous.config" "$proxy/Caddyfile"
    cp "$proxy/previous.upstream" "$proxy/upstream.caddy"
    reload || { echo "Reload failed. Both containers retained." >&2; exit 1; }
  fi
  docker rm -f "$candidate" >/dev/null
  echo "Release failed. Retained $old." >&2
  exit "$result"
}

docker run -d --name "$candidate" --restart unless-stopped \
  --log-opt max-size=10m --log-opt max-file=3 --env-file "$env_file" \
  -p "127.0.0.1:$port:8000" "$image"
trap rollback EXIT
ready "http://127.0.0.1:$port/health/ready"
switched=1
cp "deploy/$config" "$proxy/Caddyfile"
echo "reverse_proxy 127.0.0.1:$port" > "$proxy/upstream.caddy"
reload
ready "https://$domain/health/ready" --connect-to "$domain:443:127.0.0.1:443"
trap - EXIT
# Let Uvicorn drain requests and BackgroundTasks after switching new traffic.
old_image=$(docker inspect -f '{{.Config.Image}}' "$old")
docker stop --time 300 "$old"
docker rm "$old"
if [[ "$old_image" == docintel-backend:* && "$old_image" != "$image" ]]; then
  docker image rm "$old_image" || echo "Old image is still in use."
fi
echo "Serving $sha on https://$domain"

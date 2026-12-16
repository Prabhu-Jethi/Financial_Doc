#!/usr/bin/env bash
# Bootstrap TLS against the existing API before moving Vercel off port 8000.
set -euo pipefail
: "${API_DOMAIN:?Set API_DOMAIN to the public DNS name or Elastic IPv4 address for this host}"
here=$(cd "$(dirname "$0")" && pwd)
source "$here/proxy-config.sh"
config=$(proxy_config "$API_DOMAIN")
proxy="$HOME/.docintel-proxy"
mkdir -p "$proxy"
if [[ -e "$proxy/upstream.caddy" ]] || docker inspect docintel-proxy >/dev/null 2>&1; then
  echo "Proxy already configured. Use deploy.sh for updates." >&2
  exit 1
fi
curl -fsS --max-time 15 http://127.0.0.1:8000/health/ready >/dev/null
cp "$here/$config" "$proxy/Caddyfile"
echo 'reverse_proxy 127.0.0.1:8000' > "$proxy/upstream.caddy"
docker run -d --name docintel-proxy --network host --restart unless-stopped \
  --log-opt max-size=10m --log-opt max-file=3 -e API_DOMAIN="$API_DOMAIN" \
  -v "$proxy:/etc/caddy:ro" -v docintel-certs:/data -v docintel-config:/config \
  caddy:2-alpine
curl -fsS --retry 15 --retry-all-errors --retry-delay 4 --max-time 15 \
  --connect-to "$API_DOMAIN:443:127.0.0.1:443" "https://$API_DOMAIN/health/ready"

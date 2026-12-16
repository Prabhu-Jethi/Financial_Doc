#!/usr/bin/env bash
# Exercise the actual release script with fake Docker and readiness responses.
set -euo pipefail
source deploy/proxy-config.sh
for invalid in 'https://api.example.org' 'api.example.org:443' 'x..com' 'example.org/path' '01.2.3.4' '203.0.113.999'; do
  if proxy_config "$invalid" >/dev/null 2>&1; then exit 1; fi
done
work=$(mktemp -d)
trap 'rm -f "$work"/.docintel-proxy/* "$work"/Financial_Doc/backend/.env "$work/events"; rmdir "$work/.docintel-proxy" "$work/Financial_Doc/backend" "$work/Financial_Doc" "$work"' EXIT
export HOME=$work
mkdir -p "$HOME/.docintel-proxy" "$HOME/Financial_Doc/backend"
export events="$work/events"
docker() {
  echo "$*" >> "$events"
  case "$*" in
    "exec docintel-proxy printenv API_DOMAIN")
      [[ $scenario != proxy-down ]] || return 1
      echo "$test_host"
      ;;
    "build "*) [[ $scenario != build ]] ;;
    "inspect "*) echo docintel-backend:old ;;
  esac
}
curl() {
  echo "check ${*: -1}" >> "$events"
  if [[ $scenario == candidate && ${*: -1} == http:* ]] ||
     [[ $scenario == tls && ${*: -1} == https:* ]]; then
    return 22
  fi
  echo '{"status":"ready","database":"connected"}'
}
sleep() { :; }
flock() { :; }
export -f docker curl sleep flock
export scenario test_host
expect_preflight_failure() {
  local output
  : > "$events"
  if output=$(bash deploy/deploy.sh 0123456789abcdef0123456789abcdef01234567 2>&1); then
    echo "Expected a preflight failure for $scenario" >&2
    exit 1
  fi
  if [[ $output != *"$1"* ]]; then
    echo "Unexpected message for $scenario: $output" >&2
    exit 1
  fi
  if grep -Eq '^(build |run |stop |rm |exec docintel-proxy caddy reload)' "$events"; then
    echo "Preflight changed the running deployment" >&2
    exit 1
  fi
  echo "Passed $scenario"
}
scenario=missing-env
expect_preflight_failure 'backend/.env'
touch "$HOME/Financial_Doc/backend/.env"
scenario=missing-proxy-config
expect_preflight_failure 'deploy/enable-https.sh'
echo "reverse_proxy 127.0.0.1:8000" > "$HOME/.docintel-proxy/upstream.caddy"
echo "previous configuration" > "$HOME/.docintel-proxy/Caddyfile"
scenario=proxy-down
expect_preflight_failure 'Cannot read API_DOMAIN'
for scenario in build candidate tls success elastic-ip; do
  test_host=api.example.org
  if [[ $scenario == elastic-ip ]]; then test_host=203.0.113.42; fi
  : > "$events"
  echo "reverse_proxy 127.0.0.1:8000" > "$HOME/.docintel-proxy/upstream.caddy"
  echo "previous configuration" > "$HOME/.docintel-proxy/Caddyfile"
  if bash deploy/deploy.sh 0123456789abcdef0123456789abcdef01234567; then
    [[ $scenario == success || $scenario == elastic-ip ]]
    grep -q ':18001$' "$HOME/.docintel-proxy/upstream.caddy"
    grep -q '127.0.0.1:18001:8000' "$events"
    grep -q 'stop --time 300 docintel-api$' "$events"
    grep -Fq "check https://$test_host/health/ready" "$events"
    if [[ $scenario == elastic-ip ]]; then
      cmp deploy/Caddyfile.ip "$HOME/.docintel-proxy/Caddyfile"
    else
      cmp deploy/Caddyfile "$HOME/.docintel-proxy/Caddyfile"
    fi
  else
    [[ $scenario != success && $scenario != elastic-ip ]]
    grep -q ':8000$' "$HOME/.docintel-proxy/upstream.caddy"
    grep -q 'previous configuration' "$HOME/.docintel-proxy/Caddyfile"
    if grep -q '^stop ' "$events"; then exit 1; fi
    if [[ $scenario != build ]]; then grep -q 'rm -f docintel-api-18001' "$events"; fi
    if [[ $scenario == tls ]]; then
      [[ $(grep -c 'caddy reload' "$events") == 2 ]]
    fi
  fi
  echo "Passed $scenario"
done

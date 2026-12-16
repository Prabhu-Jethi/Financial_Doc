#!/usr/bin/env bash
# Choose the same certificate policy during bootstrap and subsequent releases.
proxy_config() {
  local host=$1 octet
  local -a parts
  if [[ $host =~ ^[0-9]+(\.[0-9]+){3}$ ]]; then
    IFS=. read -r -a parts <<< "$host"
    for octet in "${parts[@]}"; do
      [[ $octet =~ ^(0|[1-9][0-9]{0,2})$ ]] && (( octet <= 255 )) || return 1
    done
    printf '%s\n' Caddyfile.ip
  elif [[ $host =~ ^([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$ && ${#host} -le 253 ]]; then
    printf '%s\n' Caddyfile
  else
    echo "Use a DNS hostname or Elastic IPv4 address without a scheme, port or path." >&2
    return 1
  fi
}

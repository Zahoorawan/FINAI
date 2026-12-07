#!/usr/bin/env bash
# One-time setup of a fresh Ubuntu VM (Oracle Cloud Always Free, Ampere A1) for FinAI, then (re)start it.
# Run from the deploy folder:  bash setup.sh      Safe to run again after updating the code.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v docker >/dev/null; then
  echo "Installing Docker..."
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi

# Oracle's Ubuntu images block everything but SSH in iptables. Open HTTP/HTTPS (Caddy) and UDP (live
# voice over WebRTC; aiortc uses random ports). The cloud firewall (security list) must allow them too.
if ! sudo iptables -C INPUT -p tcp --dport 443 -j ACCEPT 2>/dev/null; then
  echo "Opening ports 80, 443 and UDP in the VM firewall..."
  sudo iptables -I INPUT 5 -p tcp --dport 80 -j ACCEPT
  sudo iptables -I INPUT 5 -p tcp --dport 443 -j ACCEPT
  sudo iptables -I INPUT 5 -p udp --dport 443 -j ACCEPT
  sudo iptables -I INPUT 5 -p udp --dport 1024:65535 -j ACCEPT
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y iptables-persistent >/dev/null
  sudo netfilter-persistent save
fi

[ -f .env ] || { echo "deploy/.env is missing (see .env.example)"; exit 1; }
sudo docker compose up -d --build
echo "Waiting for the API..."
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then break; fi
  sleep 3
done
# The demo account only (test@gmail.com / 12345678), from synthetic data. Never real statements.
sudo docker compose exec -T api python -m finai.cli seed-demo
echo "FinAI is up at https://$(grep '^FINAI_DOMAIN=' .env | cut -d= -f2)/api/health"

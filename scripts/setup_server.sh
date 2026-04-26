#!/bin/bash
# Hetzner server setup — run once on a fresh Ubuntu 22.04 server
# Usage: curl -sSL <url> | bash  OR  bash scripts/setup_server.sh

set -e

echo "=== Datamaster Server Setup ==="

# System update
sudo apt-get update && sudo apt-get upgrade -y

# Docker
sudo apt-get install -y ca-certificates curl gnupg lsb-release
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
  https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker "$USER"

# Project setup
git clone https://github.com/yourorg/datamaster.git /opt/datamaster || true
cd /opt/datamaster

# Environment
if [ ! -f .env ]; then
    cp .env.example .env
    echo ">> Edit /opt/datamaster/.env with your passwords before starting"
fi

# Pull images & start stack
docker compose pull
docker compose up -d

echo ""
echo "=== Setup complete ==="
echo "API:    http://$(hostname -I | awk '{print $1}'):8000"
echo "Flower: http://$(hostname -I | awk '{print $1}'):5555"
echo ""
echo "Monitor logs: docker compose logs -f worker"
echo "Trigger scrape: curl -X POST http://localhost:8000/pipeline/scrape/handelsregister"

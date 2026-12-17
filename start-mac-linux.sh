#!/bin/sh
# AutoCheck AI - start on Mac / Linux (Docker Desktop or Docker Engine needed)
cd "$(dirname "$0")"
docker compose up -d --build || exit 1
echo "Waiting for http://localhost:3000 ..."
for i in $(seq 1 100); do curl -s -o /dev/null http://localhost:3000/ && break; sleep 3; done
(open http://localhost:3000 || xdg-open http://localhost:3000) >/dev/null 2>&1
echo "AutoCheck AI runs at http://localhost:3000  -  stop: docker compose stop"

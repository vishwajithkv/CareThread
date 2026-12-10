#!/bin/sh
set -eu
# Run on the deployment Docker host. No database credentials are printed.
docker compose exec -T backend python -c '
import json, urllib.request
with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=10) as response:
    result = json.load(response)
assert result == {"status": "healthy", "database": "connected"}, result
print("Backend and database healthy")
'
curl --fail --silent --show-error --max-time 15 "http://127.0.0.1:${FRONTEND_PORT:-8081}/" -o /dev/null
curl --fail --silent --show-error --max-time 15 "http://127.0.0.1:${FRONTEND_PORT:-8081}/health" | python3 -c 'import json,sys; assert json.load(sys.stdin)["database"] == "connected"'
curl --fail --silent --show-error --max-time 15 "http://127.0.0.1:${FRONTEND_PORT:-8081}/api/patients/" | python3 -c 'import json,sys; assert isinstance(json.load(sys.stdin), list)'
echo 'Frontend and API proxy healthy'

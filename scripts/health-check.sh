#!/bin/sh
set -eu
# Verify over the application network, including when Jenkins runs in Docker.
# No database credentials or patient records are printed.
docker compose exec -T backend python -c '
import json
import urllib.request

with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=10) as response:
    result = json.load(response)
assert result == {"status": "healthy", "database": "connected"}, result
print("Backend and database healthy")

with urllib.request.urlopen("http://frontend:8080/", timeout=15) as response:
    assert response.status == 200
    assert b"<html" in response.read().lower(), "Frontend did not return HTML"
with urllib.request.urlopen("http://frontend:8080/health", timeout=15) as response:
    assert json.load(response) == {"status": "healthy", "database": "connected"}
with urllib.request.urlopen("http://frontend:8080/api/patients/", timeout=15) as response:
    assert isinstance(json.load(response), list)
print("Frontend and API proxy healthy")
'

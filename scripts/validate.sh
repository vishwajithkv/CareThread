#!/bin/sh
set -eu
for file in backend/main.py backend/database.py backend/requirements.txt backend/Dockerfile Dockerfile.frontend package.json package-lock.json vite.config.ts docker-compose.yml docker-compose.test.yml deploy/nginx.conf; do
    test -s "$file" || { echo "Missing required file: $file"; exit 1; }
done
python3 -c 'import ast,pathlib; [ast.parse(p.read_text(), filename=str(p)) for p in pathlib.Path("backend").rglob("*.py")]'
node --input-type=module -e '
import fs from "node:fs";
const p = JSON.parse(fs.readFileSync("package.json"));
const lock = JSON.parse(fs.readFileSync("package-lock.json"));
if (!p.scripts.build || !p.dependencies.react || !p.devDependencies.vite || lock.name !== p.name) process.exit(1);
'
docker compose config --quiet

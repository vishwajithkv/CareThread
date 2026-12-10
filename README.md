# CareThread

CareThread monitors patients, caretakers, observations and symptom alerts using the existing React 19 / TypeScript / Vite 8 / Tailwind frontend, FastAPI backend and PostgreSQL database. This project demonstrates **Architecture and Implementation of a Secure, Multi-Stage CI/CD Pipeline** with GitHub, Docker, Jenkins and Slack. No Trivy integration is included.

The existing API routes, cascade relationships, dashboard, forms and alert logic remain in place. Startup creates missing tables and seeds four disease rules only when `known_disease` is empty. Deployment never clears application data. Existing data in a host PostgreSQL installation is not automatically imported into Docker.

## Application and DevOps architecture

```mermaid
flowchart LR
    Browser -->|localhost:8081| Nginx[Non-root Nginx / React assets]
    Nginx -->|/api/* and /health| API[Non-root FastAPI :8000]
    API --> PG[(PostgreSQL :5432)]
    PG --> Volume[Persistent postgres_data volume]
```

Only the frontend publishes a port, bound to host loopback. Backend and PostgreSQL communicate on the private Compose network. Browser requests use relative `/api/` paths; Vite proxies these to port 8000 in development, and Nginx proxies them in Docker. `/health` returns 200 with database connectivity or a sanitized 503 response. CORS accepts only the configured comma-separated origins; same-origin production requests need no cross-origin permissions.

```mermaid
flowchart TD
    Developer --> GitHub
    GitHub -->|Push webhook| Jenkins
    Jenkins --> Checkout --> Validate --> BackendTests[Backend PostgreSQL integration tests]
    BackendTests --> Frontend[Available frontend tests and production build]
    Frontend --> Images[Build commit-tagged Docker images]
    Images --> Deploy[Compose deployment preserving data]
    Deploy --> Health[Backend / database / frontend / API proxy checks]
    Health --> Verification[URLs and container status]
    Jenkins -->|Started / success / failure / deployment complete| Slack
```

Tools: Git/GitHub for source control, Docker Engine and Compose v2 for packaging and deployment, Jenkins Declarative Pipeline for orchestration, and Jenkins Slack Notification plugin for notifications. Backend images use Python 3.12, frontend builds use Node 24, static assets run in unprivileged Nginx, and PostgreSQL uses version 16. Build dependencies stay out of frontend runtime images. Review and refresh base-image patches periodically; image tags based on Git commits identify application source, while upstream base tags can change.

## Linux Mint prerequisites and Docker

Use Ubuntu-based Linux Mint with sudo, Git, curl, Python 3 with venv, Node.js **24 LTS** with npm, Docker Engine, Buildx and Compose v2 supporting `up --wait`. Jenkins needs Java 21. An agent should have several GB of free RAM and enough disk for npm caches and Docker images. LMDE users must use Docker's Debian instructions instead.

Install system utilities:

```bash
sudo apt update
sudo apt install ca-certificates curl git python3 python3-venv fontconfig openjdk-21-jre
```

For Docker's apt repository on Ubuntu-based Mint, use the Ubuntu base codename rather than the Mint codename. These steps follow the [official Docker installation guide](https://docs.docker.com/engine/install/ubuntu/); review its conflicting-package instructions first if another Docker distribution is installed.

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${UBUNTU_CODENAME} stable" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update
sudo apt install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
```

Log out and back in, then run `docker info` and `docker compose version`. Docker group membership grants host administrator capabilities: grant it only to trusted deployment users.

## Environment and running with Compose

Work in this existing checkout; preserve its `origin` remote and history.

```bash
cp .env.example .env
chmod 600 .env
openssl rand -hex 32
```

Edit `.env` and replace the password placeholder with the generated value. Do not paste it into source files or commit it. `.env` is Git-ignored and excluded from image contexts. `POSTGRES_DB` and `POSTGRES_USER` default to `carethread`; `FRONTEND_PORT` defaults to `8081`; `IMAGE_TAG` defaults to `local`. `CORS_ORIGINS` is implemented in FastAPI. Backend-only variables `POSTGRES_HOST` and `POSTGRES_PORT` default to `localhost` and `5432`; Compose sets the host to `db`.

```bash
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
sh scripts/health-check.sh
docker compose ps
```

Open **http://localhost:8081** in the Linux Mint browser. Backend/database health: **http://localhost:8081/health**. API: **http://localhost:8081/api/patients/**. Internal backend port: 8000. PostgreSQL is not published. To inspect API documentation without publishing the backend, use `docker compose exec backend python -c 'import urllib.request; print(urllib.request.urlopen("http://localhost:8000/openapi.json").status)'`; local development exposes interactive docs at http://localhost:8000/docs.

If changing `FRONTEND_PORT`, set the corresponding `CORS_ORIGINS` and use that published port in your browser. The health script checks backend, frontend and proxy routes over the application network using `docker compose exec`, so it also works from a Docker-based Jenkins agent. Verify the published browser URL separately on the host.

Redeploy with the same `docker compose up` command. The stable `carethread` project name preserves the `carethread_postgres_data` volume across workspace paths. `docker compose stop` stops services; `docker compose down` removes containers but preserves the named data volume. **Never use `down -v` for deployment.** Never deploy two jobs into this same project concurrently. Switching project names creates a separate database volume.

Existing host PostgreSQL data requires an explicit `pg_dump`/restore migration and backup. PostgreSQL initialization variables only apply when the Docker data directory is empty; editing `.env` does not change existing roles or passwords. Coordinate password rotation with SQL and Jenkins Credentials. The old hardcoded password was removed; rotate it anywhere it was previously used, since Git history still contains it.

## Running without Docker

Install PostgreSQL with `sudo apt install postgresql postgresql-contrib`. Create a dedicated login and database interactively, without putting passwords on a command line:

```bash
sudo -u postgres psql
```

```sql
CREATE ROLE carethread LOGIN;
\password carethread
CREATE DATABASE carethread OWNER carethread;
\q
```

From the repository root, set the matching password securely and start the backend:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
export POSTGRES_HOST=localhost POSTGRES_DB=carethread POSTGRES_USER=carethread
read -rs -p 'Database password: ' POSTGRES_PASSWORD; echo
export POSTGRES_PASSWORD
cd backend
uvicorn main:app --reload --port 8000
```

In another terminal at the root:

```bash
npm ci
npm run dev
```

Browse http://localhost:5173. Production build: `npm run build`. Vite's preview server only previews static output; use Compose for the production API proxy.

## Tests and validation

There was no automated backend or frontend test suite in the original repository. The added backend suite uses real PostgreSQL and HTTP to exercise patient CRUD, caretaker creation/deletion, observations, alert thresholds, cascade behavior, input validation, database health and seed idempotency. A failure-path test verifies sanitized 503 health responses. Test data is isolated from deployment data.

```bash
export TEST_DB_PASSWORD="$(openssl rand -hex 32)"
docker compose -p carethread-test-local -f docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from backend-test
# Run cleanup even after test failure; this project has no persistent data volume.
docker compose -p carethread-test-local -f docker-compose.test.yml down --remove-orphans
unset TEST_DB_PASSWORD
npm ci
npm run lint
npm run build
POSTGRES_PASSWORD=validation-only sh scripts/validate.sh
```

Frontend has no `test` script; Jenkins reports that explicitly and runs the TypeScript and Vite build. If a test script is added, CI executes it with `CI=true` and propagates failures. CI also runs `npm run lint`. No passing placeholder tests are used. For an existing isolated PostgreSQL test database, export its connection variables, then run `cd backend && ../.venv/bin/python -m unittest discover -s tests -v`. Do not point the suite at application data.

## Jenkins installation and agent setup

Follow the [Jenkins Linux installation guide](https://www.jenkins.io/doc/book/installing/linux/) for the current LTS package and Java requirements. With Java 21 installed:

```bash
sudo curl -fsSL https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key -o /usr/share/keyrings/jenkins-keyring.asc
echo 'deb [signed-by=/usr/share/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/' | sudo tee /etc/apt/sources.list.d/jenkins.list
sudo apt update
sudo apt install jenkins
sudo systemctl enable --now jenkins
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
```

Open http://localhost:8080, unlock Jenkins, create an administrator and install **Pipeline**, **Git**, **GitHub**, **Credentials Binding**, **Slack Notification** and **Timestamper** plugins. Keep Jenkins and plugins patched. Set the Jenkins URL under Manage Jenkins → System.

Use a dedicated trusted Linux agent on the Docker deployment host, with label **`carethread-docker`** and one executor. Install Git, curl, Python 3, Node 24/npm, Docker CLI, Compose v2 and Buildx on that agent. Ensure Node is on the service user's PATH; your interactive user's nvm installation is not automatically available to Jenkins. Prefer a separate agent rather than controller builds. This pipeline builds and deploys to the same Docker daemon.

For a college single-machine setup where the service account is `jenkins`, Docker permissions can be configured with:

```bash
sudo usermod -aG docker jenkins
sudo systemctl restart jenkins
sudo -u jenkins -H docker info
sudo -u jenkins -H docker compose version
sudo -u jenkins -H node --version
sudo -u jenkins -H npm --version
```

Restart/reconnect a separate agent instead if it uses another account. Do not use `chmod 666 /var/run/docker.sock`. Only trusted code may run on an agent holding Docker access and deployment credentials. Do not use this production job for untrusted pull requests.

Under Manage Jenkins → Credentials → System → Global credentials, add **Secret text**, ID **`carethread-db-password`**, containing the same deployment password used on the first database initialization. Never print it or run `docker compose config` without `--quiet` in CI. Docker administrators can inspect container environment variables, so Docker access must be controlled. No passwords are baked into images.

## Pipeline job and GitHub webhook

Create a single **Pipeline** job named `CareThread`:

1. Select Pipeline script from SCM → Git.
2. Repository URL: `https://github.com/vishwajithkv/CareThread.git` (existing remote). For a private repo, select Jenkins SCM credentials with read access; never embed a token in the URL.
3. Branch specifier: **`*/main`**. Script path: `Jenkinsfile`. Enable lightweight checkout.
4. Enable **GitHub hook trigger for GITScm polling**. Do not add periodic polling, a second multibranch job, or a second webhook for the same deployment.
5. Save and run Build Now once after the files are committed and pushed, so Jenkins loads the trigger configuration. Ensure its agent label and database credential exist first.

`skipDefaultCheckout(true)` prevents the automatic workspace checkout; the Checkout stage runs `checkout scm` once and prints its commit. Reading the Jenkinsfile through lightweight SCM retrieval is still required. Builds serialize with `disableConcurrentBuilds()`. Full commit SHA images and `local` aliases are created with the same Compose build definitions used locally.

For the [Jenkins GitHub plugin](https://plugins.jenkins.io/github/), manual webhook setup is required:

1. Make Jenkins reachable from GitHub through a controlled HTTPS endpoint. GitHub cannot reach `localhost` or a private LAN address. Use a properly secured reverse proxy or temporary demo tunnel; retain Jenkins authentication.
2. GitHub repository → Settings → Webhooks → Add webhook.
3. Payload URL: **`https://YOUR-JENKINS-HOST/github-webhook/`**, including the trailing slash (and any Jenkins context path).
4. Content type: `application/json`; select **Just the push event** and enable Active. Configure a shared webhook secret in both GitHub and your Jenkins GitHub plugin's hook-secret setting if supported by the installed version; GitHub-only configuration does not provide Jenkins-side verification.
5. Save, then inspect Recent deliveries for a successful HTTP response. This job's SCM branch filter limits builds to changes on main.

Test after reviewing and committing the implementation:

```bash
git switch main
git commit --allow-empty -m "ci: verify GitHub Jenkins webhook"
git push origin main
```

Confirm one new build, matching commit SHA, eight successful stages, healthy containers and Slack notifications. Inspect the webhook delivery and Jenkins GitHub logs if no build starts. This repository does not configure your remote webhook automatically.

## Slack app and notifications

Use the [Slack Notification plugin setup instructions](https://plugins.jenkins.io/slack/). This pipeline uses a custom bot app and token, not an incoming-webhook URL:

1. Open https://api.slack.com/apps → Create New App → From scratch; name it CareThread Jenkins and select the workspace.
2. Add a bot user if needed. Under OAuth & Permissions, add bot scopes `chat:write`, `channels:read`, and `groups:read` for private-channel discovery. Invite the bot to the intended channel; no file-upload or user-email scopes are needed for these text notifications.
3. Install the app to the workspace and authorize it. Copy the Bot User OAuth Token privately. Reinstall after scope changes.
4. Jenkins → Manage Jenkins → Credentials: create Secret text ID `carethread-slack-token` with that token.
5. Manage Jenkins → System → Slack: enter workspace subdomain (not its full URL), select that credential as the integration token credential, set a default channel such as `#carethread-ci`, and enable **Custom slack app bot user**. Leave the override API URL empty for Slack.
6. In Slack invite the bot using `/invite @CareThread Jenkins`. Click Jenkins **Test Connection** and verify delivery before running the pipeline.

`slackSend` reads the global workspace, channel and credential settings. Notifications contain CareThread, build number, status and Jenkins build URL. Started is sent after checkout; deployment completed is sent after successful health verification; pipeline `post` sends success, failure, aborted or unstable notifications even when a stage fails. Notification delivery errors are logged without hiding the original build result (`failOnError: false`). Actual delivery requires a working Slack configuration and network; an unavailable Jenkins controller cannot send a message. No Slack token belongs in `.env`, Git or build logs.

## Deployment verification, persistence and recovery

Run `sh scripts/health-check.sh` and `docker compose ps`; all three services should be healthy. In the UI add a patient and caretaker, record observations and confirm dashboard/alert updates. Redeploy and confirm the patient remains. The health check only reads data.

Deploy replaces changed containers using `up -d --no-build --wait`; it never removes the database volume. This single-host demonstration may have brief interruption during container replacement. A failed deployment fails Jenkins and sends failure notification; it does not automatically restore the previous images. Preserve successful SHA tags for manual recovery:

```bash
IMAGE_TAG=PREVIOUS_SUCCESSFUL_COMMIT_SHA docker compose up -d --no-build --wait --wait-timeout 180
sh scripts/health-check.sh
```

Both previous images must exist on that host; there is no registry push in this pipeline. Back up PostgreSQL before schema changes or host maintenance. Current startup performs additive table initialization only; future destructive migrations require a separate reviewed migration plan. Local and Jenkins deployments must share the same password, database/user, port and project name; stop manual redeployments while Jenkins runs.

## Troubleshooting

| Symptom | Action |
|---|---|
| Docker permission denied | Re-login/restart the agent after group changes; verify `docker info` as the actual agent account. |
| Buildx missing | Install `docker-buildx-plugin` from Docker's apt repository. |
| PostgreSQL authentication failure | Match Jenkins/.env to the existing database role; initialization variables do not reset passwords on an existing volume. |
| Backend unhealthy | Inspect `docker compose logs --tail=100 backend db`; check connectivity and table initialization. Do not paste secrets into shared logs. |
| Frontend 502 | Check backend health and Nginx logs; verify service names and internal port 8000. |
| Port already allocated | Change `FRONTEND_PORT` and CORS origin consistently; Jenkins uses 8081 by default, Jenkins UI uses 8080. |
| npm engine/type errors | Use Node 24 and `npm ci`; do not remove lockfile or weaken TypeScript checks. |
| Slack channel/token errors | Invite bot, verify global credential and workspace subdomain, test connection; private channels require bot membership. |
| No webhook build | Verify external HTTPS delivery, main branch filter, initial manual build, GitHub plugin and one enabled hook trigger. |
| Tests fail | Read unittest output; test DB must be isolated and reachable. Failures intentionally block deployment. |
| Containers healthy but URL unreachable | Browser must run on Docker host; ports bind to 127.0.0.1. Remote users can use SSH forwarding rather than exposing database/backend. |

## Relevant project files

`backend/Dockerfile`, `Dockerfile.frontend`, `deploy/nginx.conf`, `docker-compose.yml`, `docker-compose.test.yml`, `Jenkinsfile`, `scripts/validate.sh`, `scripts/health-check.sh`, `.dockerignore`, `.env.example`, and `backend/tests/test_application.py` implement the workflow. All original routers and frontend components are retained. Previously tracked Python bytecode is left untouched; new bytecode is ignored.

## Implementation validation in this workspace

Executed successfully: `npm ci --offline`, `npm run lint`, `npm run build`, Python source parsing, shell syntax checks, both Compose configuration validations, and `git diff --check`. All three backend tests passed against a temporary local PostgreSQL 16 database; that temporary server was stopped afterward. The first backend invocation from the repository root failed to resolve backend imports; rerunning from `backend/` as documented passed. The initial frontend build and lint failures were fixed without disabling checks.

Docker image builds were attempted but blocked by Docker socket permission denial, including after a permission retry. Docker also reported a missing Buildx plugin. Container runtime health and the Jenkins/GitHub/Slack end-to-end flow have therefore **not** been verified here. Complete the manual setup above, build the images, and run the documented health checks before presenting a successful deployment.

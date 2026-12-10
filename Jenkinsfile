// Required agent: dedicated trusted Linux Docker host, Node 24, Python 3, curl, Git.
// Slack workspace/channel/token are configured globally in Manage Jenkins > System.
def notifySlack(String status, String color) {
    slackSend color: color,
        message: "CareThread | #${env.BUILD_NUMBER} | ${status} | ${env.BUILD_URL}",
        failOnError: false
}

pipeline {
    agent { label 'carethread-docker' }
    options {
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        timestamps()
        timeout(time: 40, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }
    triggers { githubPush() }
    environment {
        COMPOSE_PROJECT_NAME = 'carethread'
        // Keep these equal to the values used for the first deployment.
        POSTGRES_DB = 'carethread'
        POSTGRES_USER = 'carethread'
        FRONTEND_PORT = '8081'
        CORS_ORIGINS = 'http://localhost:8081'
        POSTGRES_PASSWORD = credentials('carethread-db-password')
    }
    stages {
        stage('Checkout') {
            steps {
                checkout scm
                sh 'git log -1 --format="Commit: %H%nSubject: %s"'
                script {
                    env.IMAGE_TAG = sh(script: 'git rev-parse HEAD', returnStdout: true).trim()
                    env.TEST_PROJECT = "carethread-test-${env.BUILD_NUMBER}"
                    notifySlack('STARTED', '#439FE0')
                }
            }
        }
        stage('Validate') {
            steps { sh 'sh scripts/validate.sh' }
        }
        stage('Backend Testing') {
            steps {
                // Installs production dependencies in the test image; runs real API/PG tests.
                sh '''
                    set +x
                    export TEST_DB_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
                    trap 'docker compose -p "$TEST_PROJECT" -f docker-compose.test.yml down --remove-orphans' EXIT
                    docker compose -p "$TEST_PROJECT" -f docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from backend-test
                '''
            }
        }
        stage('Frontend Testing and Build') {
            steps {
                sh '''
                    npm ci
                    if node -e 'process.exit(JSON.parse(require("fs").readFileSync("package.json")).scripts.test ? 0 : 1)'; then
                        CI=true npm test
                    else
                        echo 'No frontend test suite exists; production TypeScript/build checks follow.'
                    fi
                    npm run lint
                    npm run build
                '''
            }
        }
        stage('Docker Build') {
            steps {
                sh '''
                    docker compose build --pull backend frontend
                    docker tag "carethread-backend:$IMAGE_TAG" carethread-backend:local
                    docker tag "carethread-frontend:$IMAGE_TAG" carethread-frontend:local
                '''
            }
        }
        stage('Deploy') {
            steps {
                sh 'docker compose up -d --no-build --wait --wait-timeout 180'
            }
        }
        stage('Health Check') {
            steps { sh 'sh scripts/health-check.sh' }
        }
        stage('Post-deployment verification') {
            steps {
                sh '''
                    echo "CareThread: http://localhost:$FRONTEND_PORT"
                    echo "Backend/database health: http://localhost:$FRONTEND_PORT/health"
                    docker compose ps
                '''
                script { notifySlack('DEPLOYMENT COMPLETED', 'good') }
            }
        }
    }
    post {
        success { script { notifySlack('SUCCESS', 'good') } }
        failure { script { notifySlack('FAILED', 'danger') } }
        aborted { script { notifySlack('ABORTED', 'warning') } }
        unstable { script { notifySlack('UNSTABLE', 'warning') } }
    }
}

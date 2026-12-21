pipeline {
    agent any

    options {
        timestamps()
        buildDiscarder(logRotator(numToKeepStr: '15'))
        disableConcurrentBuilds()
    }

    triggers {
        githubPush()
    }

    parameters {
        string(
            name: 'APP_VERSION',
            defaultValue: 'v1.0.0',
            description: 'Application version displayed in the storefront header (change to v2.0.0 to demonstrate rolling updates).'
        )
        string(
            name: 'CLEANUP_DELAY_SECONDS',
            defaultValue: '300',
            description: 'Delay (in seconds) before Stage 8 automatically cleans up Docker and Kubernetes resources.'
        )
        booleanParam(
            name: 'RUN_RESILIENCE_DEMO',
            defaultValue: true,
            description: 'Automatically verify pod self-healing in Kubernetes after deployment.'
        )
        booleanParam(
            name: 'SKIP_CLEANUP',
            defaultValue: false,
            description: 'Check this to keep Kubernetes & Grafana running after pipeline completion (e.g., while taking screenshots or running Locust).'
        )
    }

    environment {
        DOCKERHUB_CREDS = credentials('dockerhub-credentials')
        IMAGE_TAG       = "build-${env.BUILD_NUMBER}"
        K8S_NAMESPACE   = 'shoppulse'
        MON_NAMESPACE   = 'monitoring'
    }

    stages {
        // =====================================================================
        // STAGE 1: CODE FETCH STAGE [3 Marks]
        // =====================================================================
        stage('1. Code Fetch') {
            steps {
                echo '================ STAGE 1: CODE FETCH ================'
                checkout scm
                sh '''#!/bin/bash
                    set -e
                    echo "Repository URL : $(git config --get remote.origin.url || echo 'local-repo')"
                    echo "Git Branch     : ${GIT_BRANCH:-$(git rev-parse --abbrev-ref HEAD)}"
                    echo "Commit SHA     : $(git rev-parse --short HEAD) ($(git rev-parse HEAD))"
                    echo "Commit Author  : $(git log -1 --pretty=format:'%an <%ae>')"
                    echo "Commit Message : $(git log -1 --pretty=format:'%s')"
                    echo "Checkout Status: SUCCESS"
                    git status --short
                '''
            }
        }

        // =====================================================================
        // STAGE 2: CODE BUILD STAGE [3 Marks]
        // Uses Docker (python:3.12-slim) as the isolated build agent
        // =====================================================================
        stage('2. Code Build') {
            agent {
                docker {
                    image 'python:3.12-slim'
                    reuseNode true
                    args '-e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1'
                }
            }
            steps {
                echo '================ STAGE 2: CODE BUILD (DOCKER AGENT) ================'
                sh '''#!/bin/bash
                    set -euo pipefail
                    export PATH="/tmp/.local/bin:$PATH"
                    python --version

                    for svc in catalog-service order-service frontend-service; do
                        echo "--------------------------------------------------"
                        echo "[BUILD] Resolving dependencies and building ${svc}..."
                        python -m venv "/tmp/venv-${svc}"
                        "/tmp/venv-${svc}/bin/pip" install --no-cache-dir --upgrade pip
                        "/tmp/venv-${svc}/bin/pip" install --no-cache-dir -r "services/${svc}/requirements.txt"
                        "/tmp/venv-${svc}/bin/python" -m compileall -q "services/${svc}/app"
                        echo "[BUILD] ${svc} compiled and verified successfully."
                    done
                '''
            }
        }

        // =====================================================================
        // STAGE 3: CODE UNIT TESTING STAGE [4 Marks]
        // Runs pytest for each microservice inside Docker build agent & publishes JUnit reports
        // =====================================================================
        stage('3. Code Unit Testing') {
            agent {
                docker {
                    image 'python:3.12-slim'
                    reuseNode true
                    args '-e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1'
                }
            }
            steps {
                echo '================ STAGE 3: UNIT TESTING (PYTEST) ================'
                sh '''#!/bin/bash
                    set -euo pipefail
                    mkdir -p reports/unit

                    for svc in catalog-service order-service frontend-service; do
                        echo "--------------------------------------------------"
                        echo "[UNIT TEST] Running pytest for ${svc}..."
                        python -m venv "/tmp/test-venv-${svc}"
                        "/tmp/test-venv-${svc}/bin/pip" install --no-cache-dir -r "services/${svc}/requirements.txt"
                        (
                            cd "services/${svc}"
                            "/tmp/test-venv-${svc}/bin/pytest" -v \
                                --junitxml="../../reports/unit/${svc}-junit.xml"
                        )
                    done
                '''
            }
            post {
                always {
                    junit allowEmptyResults: false, testResults: 'reports/unit/*-junit.xml'
                }
            }
        }

        // =====================================================================
        // STAGE 4: DOCKER IMAGE CREATION STAGE [4 Marks]
        // Builds, tags, and pushes all 3 microservice images to DockerHub
        // =====================================================================
        stage('4. Docker Image Creation & Push') {
            steps {
                echo '================ STAGE 4: DOCKER IMAGE BUILD & PUSH ================'
                sh '''#!/bin/bash
                    set -euo pipefail
                    echo "${DOCKERHUB_CREDS_PSW}" | docker login -u "${DOCKERHUB_CREDS_USR}" --password-stdin

                    for svc in catalog order frontend; do
                        SVC_DIR="services/${svc}-service"
                        REPO_IMAGE="${DOCKERHUB_CREDS_USR}/shoppulse-${svc}"
                        echo "[DOCKER] Building ${REPO_IMAGE}:${IMAGE_TAG} from ${SVC_DIR}..."
                        docker build \
                            --tag "${REPO_IMAGE}:${IMAGE_TAG}" \
                            --tag "${REPO_IMAGE}:latest" \
                            "${SVC_DIR}"

                        echo "[DOCKER] Pushing ${REPO_IMAGE}:${IMAGE_TAG} and :latest to DockerHub..."
                        docker push "${REPO_IMAGE}:${IMAGE_TAG}"
                        docker push "${REPO_IMAGE}:latest"
                    done

                    docker logout
                '''
            }
        }

        // =====================================================================
        // STAGE 5: FUNCTIONAL TESTING STAGE [6 Marks]
        // Launches newly built images + Selenium Standalone Chrome via Compose,
        // runs Selenium WebDriver E2E tests, publishes reports & failure screenshots
        // =====================================================================
        stage('5. Functional Testing (Selenium)') {
            steps {
                echo '================ STAGE 5: SELENIUM FUNCTIONAL TESTING ================'
                sh '''#!/bin/bash
                    set -euo pipefail
                    rm -rf reports/functional
                    mkdir -p reports/functional/screenshots
                    chmod -R 777 reports/functional

                    export CATALOG_IMAGE="${DOCKERHUB_CREDS_USR}/shoppulse-catalog:${IMAGE_TAG}"
                    export ORDER_IMAGE="${DOCKERHUB_CREDS_USR}/shoppulse-order:${IMAGE_TAG}"
                    export FRONTEND_IMAGE="${DOCKERHUB_CREDS_USR}/shoppulse-frontend:${IMAGE_TAG}"
                    export APP_VERSION="${APP_VERSION}"

                    docker compose -f docker-compose.test.yml up \
                        --build \
                        --abort-on-container-exit \
                        --exit-code-from functional-tests
                '''
            }
            post {
                always {
                    sh '''
                        docker compose -f docker-compose.test.yml down -v --remove-orphans || true
                    '''
                    junit allowEmptyResults: true, testResults: 'reports/functional/selenium-junit.xml'
                    archiveArtifacts artifacts: 'reports/functional/selenium-report.html, reports/functional/screenshots/*.png', allowEmptyArchive: true
                }
            }
        }

        // =====================================================================
        // STAGE 6: KUBERNETES DEPLOYMENT STAGE [15 Marks]
        // Deploys microservices, Services, PV/PVC, PostgreSQL, HPA on Minikube
        // =====================================================================
        stage('6. Kubernetes Deployment (Minikube)') {
            steps {
                echo '================ STAGE 6: KUBERNETES DEPLOYMENT ================'
                sh '''#!/bin/bash
                    set -euo pipefail
                    export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"

                    echo "[K8S] Verifying Minikube cluster connectivity..."
                    kubectl cluster-info
                    kubectl get nodes

                    echo "[K8S] Rendering Kubernetes manifests with DockerHub images (${DOCKERHUB_CREDS_USR}/*:${IMAGE_TAG})..."
                    rm -rf rendered_k8s
                    cp -r k8s rendered_k8s
                    sed -i "s|PLACEHOLDER_DOCKERHUB_USER|${DOCKERHUB_CREDS_USR}|g" rendered_k8s/*.yaml
                    sed -i "s|PLACEHOLDER_IMAGE_TAG|${IMAGE_TAG}|g" rendered_k8s/*.yaml
                    sed -i "s|PLACEHOLDER_APP_VERSION|${APP_VERSION}|g" rendered_k8s/*.yaml

                    echo "[K8S] Applying manifests..."
                    kubectl apply -f rendered_k8s/00-namespace.yaml
                    kubectl apply -f rendered_k8s/01-config-secret.yaml
                    kubectl apply -f rendered_k8s/02-postgres-storage.yaml
                    kubectl apply -f rendered_k8s/03-postgres.yaml
                    kubectl rollout status deployment/postgres -n ${K8S_NAMESPACE} --timeout=180s

                    kubectl apply -f rendered_k8s/04-catalog-service.yaml
                    kubectl apply -f rendered_k8s/05-order-service.yaml
                    kubectl apply -f rendered_k8s/06-frontend-service.yaml
                    kubectl apply -f rendered_k8s/07-hpa.yaml

                    echo "[K8S] Waiting for all microservice deployments to become ready..."
                    kubectl rollout status deployment/catalog-service -n ${K8S_NAMESPACE} --timeout=180s
                    kubectl rollout status deployment/order-service -n ${K8S_NAMESPACE} --timeout=180s
                    kubectl rollout status deployment/frontend-service -n ${K8S_NAMESPACE} --timeout=180s

                    echo "[K8S] Deployed Resources Summary:"
                    kubectl get all,pv,pvc,hpa -n ${K8S_NAMESPACE}

                    MINIKUBE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
                    echo "[K8S] Verifying application endpoint at http://${MINIKUBE_IP}:30080/api/status ..."
                    sleep 5
                    curl -sf "http://${MINIKUBE_IP}:30080/api/status" | python3 -m json.tool
                '''

                script {
                    if (params.RUN_RESILIENCE_DEMO) {
                        echo '[K8S] Running automated Fault Tolerance & Self-Healing verification...'
                        sh 'chmod +x scripts/demo_fault_tolerance.sh && ./scripts/demo_fault_tolerance.sh'
                    }
                }
            }
        }

        // =====================================================================
        // STAGE 7: PROMETHEUS & GRAFANA MONITORING STAGE [12 Marks]
        // Deploys kube-state-metrics, Prometheus, and pre-configured Grafana
        // =====================================================================
        stage('7. Prometheus & Grafana Monitoring') {
            steps {
                echo '================ STAGE 7: PROMETHEUS & GRAFANA ================'
                sh '''#!/bin/bash
                    set -euo pipefail
                    export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"

                    kubectl apply -f monitoring/00-namespace.yaml
                    kubectl apply -f monitoring/01-kube-state-metrics.yaml
                    kubectl apply -f monitoring/02-prometheus-rbac.yaml
                    kubectl apply -f monitoring/03-prometheus-config.yaml
                    kubectl apply -f monitoring/04-prometheus.yaml
                    kubectl apply -f monitoring/05-grafana-config.yaml
                    kubectl apply -f monitoring/06-grafana-dashboard.yaml
                    kubectl apply -f monitoring/07-grafana.yaml

                    kubectl rollout status deployment/kube-state-metrics -n ${MON_NAMESPACE} --timeout=180s
                    kubectl rollout status deployment/prometheus -n ${MON_NAMESPACE} --timeout=180s
                    kubectl rollout status deployment/grafana -n ${MON_NAMESPACE} --timeout=180s

                    kubectl get all -n ${MON_NAMESPACE}

                    MINIKUBE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
                    echo "=============================================================="
                    echo "  ShopPulse App UI : http://${MINIKUBE_IP}:30080"
                    echo "  Prometheus UI    : http://${MINIKUBE_IP}:30090"
                    echo "  Grafana UI       : http://${MINIKUBE_IP}:30030  (admin / admin123)"
                    echo "=============================================================="

                    curl -sf "http://${MINIKUBE_IP}:30090/-/healthy" && echo "Prometheus healthy!"
                    curl -sf "http://${MINIKUBE_IP}:30030/api/health" && echo "Grafana healthy!"
                '''
            }
        }

        // =====================================================================
        // STAGE 8: CLEANUP STAGE [3 Marks]
        // Waits configured delay for verification, then removes Docker & K8s resources
        // =====================================================================
        stage('8. Cleanup') {
            steps {
                script {
                    if (params.SKIP_CLEANUP) {
                        echo '================ STAGE 8: CLEANUP SKIPPED BY PARAMETER ================'
                        echo 'Application, Prometheus, and Grafana remain running for manual evaluation/screenshots.'
                        echo 'Run ./scripts/cleanup.sh manually when finished.'
                    } else {
                        echo "================ STAGE 8: CLEANUP (Waiting ${params.CLEANUP_DELAY_SECONDS}s) ================"
                        sh """#!/bin/bash
                            set -euo pipefail
                            echo "[CLEANUP] Waiting ${params.CLEANUP_DELAY_SECONDS} seconds for application and monitoring verification..."
                            sleep ${params.CLEANUP_DELAY_SECONDS}
                            chmod +x scripts/cleanup.sh
                            DOCKERHUB_USER="${DOCKERHUB_CREDS_USR}" ./scripts/cleanup.sh
                        """
                    }
                }
            }
        }
    }

    post {
        success {
            echo "Pipeline SUCCEEDED for ShopPulse ${params.APP_VERSION} (Build #${env.BUILD_NUMBER})!"
        }
        failure {
            echo "Pipeline FAILED at build #${env.BUILD_NUMBER}. Subsequent stages were halted."
        }
    }
}

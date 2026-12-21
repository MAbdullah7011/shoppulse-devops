#!/usr/bin/env bash
# ==============================================================================
# Stage 8 Cleanup Script:
#   1. Stops and removes all Docker containers associated with ShopPulse
#   2. Deletes locally built ShopPulse Docker images
#   3. Removes Kubernetes application resources (Deployments, Services, HPA, PVC, PV, Namespace)
#   4. Removes Prometheus, Grafana, and kube-state-metrics monitoring components
# ==============================================================================
set -euo pipefail

export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
DOCKERHUB_USER="${DOCKERHUB_USER:-}"

echo "================ SHOPPULSE CLEANUP STARTED ================"

echo "[1/4] Stopping and removing Docker containers..."
docker compose -f docker-compose.test.yml down -v --remove-orphans 2>/dev/null || true
docker compose -f docker-compose.yml down -v --remove-orphans 2>/dev/null || true
APP_CONTAINERS=$(docker ps -a --filter "name=shoppulse" -q || true)
if [ -n "${APP_CONTAINERS}" ]; then
    docker rm -f ${APP_CONTAINERS} || true
fi

echo "[2/4] Removing locally generated ShopPulse Docker images..."
IMG_PATTERN="shoppulse-"
IMAGES=$(docker images --format "{{.Repository}}:{{.Tag}}" | grep "${IMG_PATTERN}" || true)
if [ -n "${IMAGES}" ]; then
    echo "${IMAGES}" | xargs -r docker rmi -f || true
fi
if [ -n "${DOCKERHUB_USER}" ]; then
    HUB_IMAGES=$(docker images --format "{{.Repository}}:{{.Tag}}" | grep "^${DOCKERHUB_USER}/shoppulse-" || true)
    if [ -n "${HUB_IMAGES}" ]; then
        echo "${HUB_IMAGES}" | xargs -r docker rmi -f || true
    fi
fi

echo "[3/4] Removing Kubernetes application resources (Deployments, Services, HPA, PVC, PV)..."
kubectl delete hpa --all -n shoppulse --ignore-not-found=true || true
kubectl delete all --all -n shoppulse --ignore-not-found=true || true
kubectl delete pvc --all -n shoppulse --ignore-not-found=true || true
kubectl delete configmap,secret --all -n shoppulse --ignore-not-found=true || true
kubectl delete namespace shoppulse --ignore-not-found=true --wait=true || true
kubectl delete pv postgres-pv --ignore-not-found=true || true

echo "[4/4] Removing Prometheus, Grafana, and kube-state-metrics resources..."
kubectl delete namespace monitoring --ignore-not-found=true --wait=true || true
kubectl delete clusterrole prometheus kube-state-metrics --ignore-not-found=true || true
kubectl delete clusterrolebinding prometheus kube-state-metrics --ignore-not-found=true || true

# Stop any EC2 socat forwarders if running
pkill -f "socat TCP-LISTEN:30080" 2>/dev/null || true
pkill -f "socat TCP-LISTEN:30090" 2>/dev/null || true
pkill -f "socat TCP-LISTEN:30030" 2>/dev/null || true

echo "================ SHOPPULSE CLEANUP COMPLETED ================"
kubectl get namespaces

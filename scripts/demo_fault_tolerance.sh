#!/usr/bin/env bash
# ==============================================================================
# Demonstrate Kubernetes Fault Tolerance, Automatic Pod Recovery, & Data Persistence
# ==============================================================================
set -euo pipefail

NAMESPACE="shoppulse"
MINIKUBE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
APP_URL="http://${MINIKUBE_IP}:30080"

echo "============================================================"
echo " FAULT TOLERANCE & RECOVERY DEMONSTRATION"
echo "============================================================"

echo "[1] Current frontend & order pods BEFORE simulated failure:"
kubectl get pods -n "${NAMESPACE}" -l 'app in (frontend-service,order-service,postgres)' -o wide

TARGET_POD=$(kubectl get pods -n "${NAMESPACE}" -l app=frontend-service -o jsonpath='{.items[0].metadata.name}')
echo ""
echo "[2] Simulating unexpected termination of pod: ${TARGET_POD}"
kubectl delete pod "${TARGET_POD}" -n "${NAMESPACE}" --grace-period=0 --force || kubectl delete pod "${TARGET_POD}" -n "${NAMESPACE}"

echo ""
echo "[3] Probing application availability during recovery (10 consecutive checks):"
SUCCESS_COUNT=0
for i in $(seq 1 10); do
    HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" "${APP_URL}/api/status" || echo "000")
    echo "    Probe #${i}: HTTP ${HTTP_CODE}"
    if [ "${HTTP_CODE}" = "200" ]; then
        SUCCESS_COUNT=$((SUCCESS_COUNT + 1))
    fi
    sleep 2
done
echo "    Availability during pod failure: ${SUCCESS_COUNT}/10 requests succeeded."

echo ""
echo "[4] Waiting for ReplicaSet controller to restore desired pod replicas..."
kubectl rollout status deployment/frontend-service -n "${NAMESPACE}" --timeout=120s
kubectl get pods -n "${NAMESPACE}" -l app=frontend-service -o wide

echo ""
echo "[5] Verifying application & persistent database remain fully operational:"
curl -sf "${APP_URL}/api/status" | python3 -m json.tool
PRODUCT_COUNT=$(curl -sf "${APP_URL}/api/products" | python3 -c "import sys, json; print(len(json.load(sys.stdin)))")
echo "    Persisted catalog products accessible: ${PRODUCT_COUNT}"
echo "============================================================"
echo " FAULT TOLERANCE VERIFICATION COMPLETE"
echo "============================================================"

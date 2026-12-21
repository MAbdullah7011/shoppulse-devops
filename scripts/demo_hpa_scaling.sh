#!/usr/bin/env bash
# ==============================================================================
# Demonstrate Kubernetes Horizontal Pod Autoscaling (HPA) under progressive load
# ==============================================================================
set -euo pipefail

NAMESPACE="shoppulse"
MINIKUBE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
APP_URL="http://${MINIKUBE_IP}:30080"

echo "=== Initial HPA & Pod State ==="
kubectl get hpa,pods -n "${NAMESPACE}"

echo ""
echo "=== Starting Progressive Load Ramp (Low -> Medium -> High) ==="
python3 load-testing/load_generator.py \
    --url "${APP_URL}" \
    --progressive \
    --workers 40 \
    --duration 90 \
    --iterations 55000

echo ""
echo "=== Post-Load HPA & Pod State (Peak Replicas) ==="
kubectl get hpa,pods -n "${NAMESPACE}"
kubectl top pods -n "${NAMESPACE}" || true

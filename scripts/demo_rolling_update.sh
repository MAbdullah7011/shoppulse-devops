#!/usr/bin/env bash
# ==============================================================================
# Demonstrate Zero-Downtime Kubernetes Rolling Update (v1.0.0 -> v2.0.0)
# ==============================================================================
set -euo pipefail

NAMESPACE="shoppulse"
NEW_VERSION="${1:-v2.0.0}"
MINIKUBE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
APP_URL="http://${MINIKUBE_IP}:30080"

echo "============================================================"
echo " ZERO-DOWNTIME ROLLING UPDATE DEMO -> ${NEW_VERSION}"
echo "============================================================"

echo "[1] Version BEFORE rolling update:"
curl -sf "${APP_URL}/health"
echo ""

echo "[2] Starting continuous availability monitor in background..."
PROBE_LOG="/tmp/rolling_update_probes.log"
rm -f "${PROBE_LOG}"
(
    for i in $(seq 1 30); do
        RESP=$(curl -s --max-time 2 "${APP_URL}/health" || echo '{"status":"error"}')
        echo "probe_${i} $(date +%H:%M:%S) ${RESP}" >> "${PROBE_LOG}"
        sleep 1
    done
) &
MONITOR_PID=$!

echo "[3] Triggering rolling update on frontend-service (APP_VERSION=${NEW_VERSION})..."
kubectl set env deployment/frontend-service -n "${NAMESPACE}" APP_VERSION="${NEW_VERSION}"
kubectl annotate deployment/frontend-service -n "${NAMESPACE}" \
    kubernetes.io/change-cause="Rolling update frontend-service to ${NEW_VERSION}" --overwrite

kubectl rollout status deployment/frontend-service -n "${NAMESPACE}" --timeout=180s
wait "${MONITOR_PID}" || true

echo ""
echo "[4] Rollout History:"
kubectl rollout history deployment/frontend-service -n "${NAMESPACE}"

echo ""
echo "[5] Availability Probe Summary during Rolling Update:"
TOTAL=$(wc -l < "${PROBE_LOG}")
OK=$(grep -c '"healthy"' "${PROBE_LOG}" || true)
V_NEW=$(grep -c "\"${NEW_VERSION}\"" "${PROBE_LOG}" || true)
echo "    Total probes : ${TOTAL}"
echo "    HTTP 200 OK  : ${OK}/${TOTAL}"
echo "    Serving ${NEW_VERSION} : ${V_NEW} probes"
head -n 5 "${PROBE_LOG}"
echo "    ..."
tail -n 5 "${PROBE_LOG}"

echo ""
echo "[6] Current running frontend pods:"
kubectl get pods -n "${NAMESPACE}" -l app=frontend-service -o wide

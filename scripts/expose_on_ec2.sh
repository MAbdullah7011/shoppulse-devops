#!/usr/bin/env bash
# ==============================================================================
# Expose Minikube NodePorts on AWS EC2 Public Interface (0.0.0.0)
# Makes ShopPulse (:30080), Prometheus (:30090), and Grafana (:30030) directly
# reachable from your laptop browser via http://<EC2_PUBLIC_IP>:<PORT>
# ==============================================================================
set -euo pipefail

MINIKUBE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
PUBLIC_IP=$(curl -s --max-time 3 http://checkip.amazonaws.com || hostname -I | awk '{print $1}')

echo "Forwarding EC2 host ports -> Minikube (${MINIKUBE_IP})..."
pkill -f "socat TCP-LISTEN:30080" 2>/dev/null || true
pkill -f "socat TCP-LISTEN:30090" 2>/dev/null || true
pkill -f "socat TCP-LISTEN:30030" 2>/dev/null || true

nohup socat TCP-LISTEN:30080,fork,reuseaddr TCP:${MINIKUBE_IP}:30080 >/tmp/fwd-app.log 2>&1 &
nohup socat TCP-LISTEN:30090,fork,reuseaddr TCP:${MINIKUBE_IP}:30090 >/tmp/fwd-prom.log 2>&1 &
nohup socat TCP-LISTEN:30030,fork,reuseaddr TCP:${MINIKUBE_IP}:30030 >/tmp/fwd-graf.log 2>&1 &

echo "=================================================================="
echo " External URLs (Ensure EC2 Security Group allows 30080/30090/30030)"
echo "  ShopPulse Storefront : http://${PUBLIC_IP}:30080"
echo "  Prometheus UI        : http://${PUBLIC_IP}:30090"
echo "  Grafana Dashboard    : http://${PUBLIC_IP}:30030 (admin / admin123)"
echo "=================================================================="

#!/usr/bin/env bash
# ==============================================================================
# ShopPulse DevOps Lab Project — AWS EC2 Ubuntu (22.04 / 24.04) Bootstrap Script
# Installs: Java 17, Jenkins LTS, Docker + Compose, kubectl, Minikube, socat, Locust
# Recommended EC2 Instance: t3.medium (2 vCPU, 4 GB RAM) or t3.large (2 vCPU, 8 GB RAM)
# Storage: 30 GB gp3 EBS volume
# ==============================================================================
set -euo pipefail

echo "[1/7] Updating system packages and installing prerequisites..."
sudo apt-get update -y
sudo apt-get install -y \
    ca-certificates curl gnupg lsb-release git jq socat \
    python3 python3-pip python3-venv fontconfig openjdk-17-jre

echo "[2/7] Installing Docker Engine & Docker Compose plugin..."
if ! command -v docker >/dev/null 2>&1; then
    sudo install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    sudo chmod a+r /etc/apt/keyrings/docker.gpg
    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
      $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
      sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
    sudo apt-get update -y
    sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker
sudo usermod -aG docker "${USER}"

echo "[3/7] Installing Jenkins LTS..."
if ! command -v jenkins >/dev/null 2>&1; then
    sudo wget -O /usr/share/keyrings/jenkins-keyring.asc \
      https://pkg.jenkins.io/debian-stable/jenkins.io-2023.key
    echo "deb [signed-by=/usr/share/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" | \
      sudo tee /etc/apt/sources.list.d/jenkins.list > /dev/null
    sudo apt-get update -y
    sudo apt-get install -y jenkins
fi
sudo usermod -aG docker jenkins
sudo systemctl enable --now jenkins

echo "[4/7] Installing kubectl and Minikube..."
if ! command -v kubectl >/dev/null 2>&1; then
    KUBECTL_VER=$(curl -L -s https://dl.k8s.io/release/stable.txt)
    curl -LO "https://dl.k8s.io/release/${KUBECTL_VER}/bin/linux/amd64/kubectl"
    sudo install -o root -g root -m 0755 kubectl /usr/local/bin/kubectl
    rm -f kubectl
fi

if ! command -v minikube >/dev/null 2>&1; then
    curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
    sudo install minikube-linux-amd64 /usr/local/bin/minikube
    rm -f minikube-linux-amd64
fi

echo "[5/7] Installing Locust load-testing tool..."
python3 -m pip install --user --break-system-packages locust requests 2>/dev/null || \
    python3 -m pip install --user locust requests

echo "[6/7] Starting Minikube with metrics-server addon..."
# Dynamically choose safe memory allocation based on EC2 total RAM
TOTAL_MEM_MB=$(free -m | awk '/^Mem:/{print $2}')
if [ "${TOTAL_MEM_MB}" -ge 7000 ]; then
    MK_MEM=4096
else
    MK_MEM=2400
fi
echo "Detected ${TOTAL_MEM_MB} MiB RAM; starting Minikube with ${MK_MEM} MiB..."

sg docker -c "minikube start --driver=docker --cpus=2 --memory=${MK_MEM} --addons=metrics-server"
sg docker -c "minikube status"

echo "[7/7] Sharing flattened kubeconfig with Jenkins user..."
sudo mkdir -p /var/lib/jenkins/.kube
kubectl config view --raw --flatten | sudo tee /var/lib/jenkins/.kube/config > /dev/null
sudo chown -R jenkins:jenkins /var/lib/jenkins/.kube
sudo chmod 600 /var/lib/jenkins/.kube/config
sudo systemctl restart jenkins

echo ""
echo "========================================================================"
echo " EC2 DevOps Environment Setup Complete!"
echo "------------------------------------------------------------------------"
echo " Jenkins URL   : http://$(curl -s http://checkip.amazonaws.com || hostname -I | awk '{print $1}'):8080"
echo " Initial Admin : sudo cat /var/lib/jenkins/secrets/initialAdminPassword"
echo " Minikube IP   : $(sg docker -c 'minikube ip')"
echo " IMPORTANT     : Log out and log back in (or run 'newgrp docker') so your"
echo "                 current shell picks up the docker group."
echo "========================================================================"

# Step-by-Step Execution & Screenshot Guide (Manual Steps Only)

All source code, unit tests, Selenium tests, Dockerfiles, Jenkinsfile, Kubernetes manifests, Prometheus/Grafana configs, load-testing scripts, and the formatted `.docx` report are already prepared.  
This guide lists **only the manual actions** you must execute in your own AWS, GitHub, and DockerHub accounts, along with the **exact screenshots** to paste into `ShopPulse_DevOps_Project_Report.docx`.

---

## Step 1: Create GitHub Repository & Push Project Code

1. Create a **public** GitHub repository (e.g., `shoppulse-devops`) under your GitHub account.
2. From the `shoppulse-devops/` directory on your machine, push the code:
   ```bash
   git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/shoppulse-devops.git
   git branch -M main
   git push -u origin main
   ```
3. **Report Fill-in:** Record your GitHub repository URL in the Title Page & Section 10 of the `.docx` report.

---

## Step 2: Create DockerHub Access Token

1. Log in to [DockerHub](https://hub.docker.com/).
2. Go to **Account Settings → Personal Access Tokens → Generate New Token** (Read & Write scope).
3. Save the username and token — you will add them as Jenkins credentials (`dockerhub-credentials`) in Step 4.
4. **Report Fill-in:** Record your DockerHub image references (`<USER>/shoppulse-catalog`, `<USER>/shoppulse-order`, `<USER>/shoppulse-frontend`) in Section 10.

---

## Step 3: Launch AWS EC2 Instance & Run Bootstrap Script

1. In AWS Console → **EC2 → Launch Instance**:
   - **Name:** `shoppulse-devops-server`
   - **AMI:** Ubuntu Server 24.04 LTS (or 22.04 LTS) — **64-bit (x86)**
   - **Instance Type:** `t3.medium` (2 vCPU, 4 GB RAM) — or `t3.large` (2 vCPU, 8 GB RAM) for fastest performance
   - **Storage:** `30 GiB` gp3 EBS volume
   - **Security Group Inbound Rules (TCP):**
     - `22` (SSH — My IP)
     - `8080` (Jenkins & GitHub Webhook — `0.0.0.0/0`)
     - `30080` (ShopPulse Frontend UI — `0.0.0.0/0`)
     - `30090` (Prometheus UI — `0.0.0.0/0`)
     - `30030` (Grafana UI — `0.0.0.0/0`)
     - `8089` (Locust Web UI, optional — `0.0.0.0/0`)
2. SSH into the EC2 instance and clone your repository:
   ```bash
   ssh -i your-key.pem ubuntu@<EC2_PUBLIC_IP>
   git clone https://github.com/<YOUR_GITHUB_USERNAME>/shoppulse-devops.git
   cd shoppulse-devops
   chmod +x scripts/*.sh
   ./scripts/ec2_setup.sh
   ```
3. Log out and SSH back in (or run `newgrp docker`) so your shell picks up the `docker` group.
4. Retrieve the initial Jenkins admin password:
   ```bash
   sudo cat /var/lib/jenkins/secrets/initialAdminPassword
   ```
5. **Screenshot #1 (Section 3.1):** AWS EC2 Instance Summary showing running instance state, public IPv4 address, and inbound Security Group rules.

---

## Step 4: Configure Jenkins, Plugins, Credentials & GitHub Webhook

1. Open `http://<EC2_PUBLIC_IP>:8080` in your browser, paste the admin password, and choose **Install suggested plugins**.
2. Go to **Manage Jenkins → Plugins → Available plugins** and install:
   - **Docker Pipeline** (`docker-workflow`)
   - **GitHub Integration Plugin** (`github`)
   - **JUnit Plugin** (usually pre-installed)
   - Restart Jenkins if prompted.
3. Add DockerHub credentials:
   - **Manage Jenkins → Credentials → System → Global credentials → Add Credentials**
   - **Kind:** Username with password
   - **ID:** `dockerhub-credentials` *(must match exactly!)*
   - **Username:** `<YOUR_DOCKERHUB_USERNAME>`
   - **Password:** `<YOUR_DOCKERHUB_ACCESS_TOKEN>`
4. Create the Pipeline Job:
   - **New Item → Name:** `shoppulse-cicd-pipeline` → Select **Pipeline** → OK.
   - Under **Triggers**, check **GitHub hook trigger for GITScm polling**.
   - Under **Pipeline**:
     - Definition: **Pipeline script from SCM**
     - SCM: **Git**
     - Repository URL: `https://github.com/<YOUR_GITHUB_USERNAME>/shoppulse-devops.git`
     - Branch Specifier: `*/main`
     - Script Path: `Jenkinsfile`
   - Click **Save**.
5. Configure GitHub Webhook:
   - Open your GitHub repo → **Settings → Webhooks → Add webhook**
   - **Payload URL:** `http://<EC2_PUBLIC_IP>:8080/github-webhook/`
   - **Content type:** `application/json`
   - **Events:** Just the `push` event → **Add webhook**.
6. **Screenshot #2 (Section 3.2):** GitHub Webhook configuration showing a green checkmark delivery (`200 OK`) after a commit/push.

---

## Step 5: Trigger Pipeline & Capture CI/CD Stage Screenshots

### Run A: Initial Full Deployment (Keep Resources Running for Experiments)
1. Click **Build with Parameters** on `shoppulse-cicd-pipeline`:
   - `APP_VERSION`: `v1.0.0`
   - `CLEANUP_DELAY_SECONDS`: `300`
   - `RUN_RESILIENCE_DEMO`: `true`
   - `SKIP_CLEANUP`: **checked (`true`)** *(so K8s, Prometheus & Grafana stay up while you capture all screenshots and run Locust!)*
2. Alternatively, push a small commit to GitHub (`git commit --allow-empty -m "Trigger webhook build" && git push`) to demonstrate automatic Webhook triggering!
3. Capture these screenshots from Jenkins & DockerHub:
   - **Screenshot #3 (Section 4.1):** Jenkins Pipeline Stage View showing all stages green.
   - **Screenshot #4 (Section 4.2):** Jenkins Console Output of Stage 1 (Code Fetch showing repo URL, branch, commit SHA) & Stage 2 (Docker build agent output).
   - **Screenshot #5 (Section 4.3):** Jenkins JUnit Test Result Trend / Report showing all unit tests AND Selenium functional tests passing.
   - **Screenshot #6 (Section 4.4):** DockerHub repositories showing pushed `shoppulse-catalog`, `shoppulse-order`, and `shoppulse-frontend` images with `build-<N>` and `latest` tags.
   - **Screenshot #7 (Section 4.5):** Optional failure-screenshot proof (you can also view the archived `reports/functional/selenium-report.html` and `PASSED_*.png` screenshots in Jenkins Build Artifacts!).

---

## Step 6: Expose Services on EC2 & Verify Application + Kubernetes

On your EC2 SSH terminal:
```bash
cd ~/shoppulse-devops
./scripts/expose_on_ec2.sh
kubectl get all,pv,pvc,hpa -n shoppulse
kubectl get all -n monitoring
```

1. Open ShopPulse in your browser: `http://<EC2_PUBLIC_IP>:30080`
   - Verify all 4 health badges are green (`Frontend: Healthy`, `Catalog: Healthy`, `Orders: Healthy`, `PostgreSQL: Connected`).
   - Add a sample product and place an order in the UI.
   - **Screenshot #8 (Section 6.1):** ShopPulse Web Storefront showing `v1.0.0`, pod hostname, green health badges, products, and confirmed orders.
   - **Screenshot #9 (Section 6.2):** Terminal output of `kubectl get all,pv,pvc,hpa -n shoppulse`.

---

## Step 7: Execute Kubernetes Resilience, Rolling Update, HPA & Performance Experiments

### 7A. Fault Tolerance & Pod Recovery Demo
```bash
./scripts/demo_fault_tolerance.sh
```
- **Screenshot #10 (Section 8.3):** Terminal output showing forced pod deletion, HTTP 200 probes during recovery, automatic replacement pod creation by ReplicaSet, and persisted PostgreSQL products intact.

### 7B. Zero-Downtime Rolling Update Demo (`v1.0.0` → `v2.0.0`)
```bash
./scripts/demo_rolling_update.sh v2.0.0
```
- Refresh `http://<EC2_PUBLIC_IP>:30080` in your browser to see the `v2.0.0` badge!
- **Screenshot #11 (Section 8.4):** Terminal output showing `kubectl rollout status`, `kubectl rollout history`, 30/30 HTTP 200 probes during transition, and browser badge updated to `v2.0.0`.

### 7C. Prometheus & Grafana Monitoring Setup Check
1. Open Prometheus: `http://<EC2_PUBLIC_IP>:30090/targets`
   - Verify all scrape jobs (`prometheus`, `shoppulse-microservices`, `kube-state-metrics`, `kubernetes-cadvisor`) are **UP**.
   - **Screenshot #12 (Section 7.2):** Prometheus Targets page showing all targets `UP`.
2. Open Grafana: `http://<EC2_PUBLIC_IP>:30030` (login: `admin` / `admin123`)
   - The **ShopPulse Microservices & Kubernetes Performance** dashboard loads automatically as the Home Dashboard!
   - Also open **Connections → Data sources** to verify Prometheus is provisioned.
   - **Screenshot #13 (Section 7.3):** Grafana Dashboard showing live CPU, memory, replicas, pod availability, throughput, and response time panels under normal load.

### 7D. Workload Generation, HPA Scaling & Before-vs-After Performance Evaluation
Run the automated benchmark script (this runs Normal Load → High Load without HPA → High Load with HPA and saves exact numbers to `load-testing/results/performance_comparison.csv`):
```bash
MINIKUBE_IP=$(kubectl get nodes -o jsonpath='{.items[0].status.addresses[?(@.type=="InternalIP")].address}')
python3 load-testing/run_performance_eval.py --url "http://${MINIKUBE_IP}:30080"
```
*(Optional — run Locust Web UI to capture Locust charts too:)*
```bash
locust -f load-testing/locustfile.py --host "http://${MINIKUBE_IP}:30080" --web-host 0.0.0.0 --web-port 8089
# Open http://<EC2_PUBLIC_IP>:8089, run 50 users (spawn rate 5/s) for 2 minutes
```
While high load is active, open another SSH terminal and run:
```bash
kubectl get hpa -n shoppulse -w
kubectl top pods -n shoppulse
```
- **Screenshot #14 (Section 8.1):** `kubectl get hpa -n shoppulse` and `kubectl get pods -n shoppulse` showing `order-service` scaling from `1` replica up to `4-5` replicas as CPU crosses 50%.
- **Screenshot #15 (Section 8.2):** Grafana Dashboard under peak load clearly showing the CPU spike, replica step-up graph, throughput rise, and P95 latency improvement after HPA scaling.
- **Screenshot #16 (Section 8.2):** Locust UI Charts OR terminal output of `run_performance_eval.py` comparison table.
- **Report Fill-in:** Copy the exact measured numbers from `load-testing/results/performance_comparison.csv` into **Tables 8.1 and 8.2** in `ShopPulse_DevOps_Project_Report.docx`.

---

## Step 8: Run Automated Cleanup Verification (Stage 8)

To demonstrate full end-to-end automated cleanup via Jenkins:
1. Trigger `shoppulse-cicd-pipeline` via **Build with Parameters** with:
   - `SKIP_CLEANUP`: **unchecked (`false`)**
   - `CLEANUP_DELAY_SECONDS`: `60` *(or `300`)*
2. Watch Stage 8 wait the configured delay and automatically delete all ShopPulse Docker containers, local images, Kubernetes `shoppulse` namespace/PV/PVC/HPA, and `monitoring` namespace (Prometheus & Grafana).
3. **Screenshot #17 (Section 4.8):** Jenkins Stage 8 Cleanup console logs showing the delay, Docker cleanup, and `kubectl get namespaces` confirming `shoppulse` and `monitoring` are completely removed.
4. **Important AWS Cost Tip:** When finished capturing everything, **Stop or Terminate** your AWS EC2 instance so you do not incur ongoing AWS charges!

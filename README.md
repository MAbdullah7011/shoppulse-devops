# ShopPulse — Automated, Scalable, and Resilient Microservices Deployment & Monitoring System

**Course:** CSC418 – DevOps for Cloud Computing (BCT VII)  
**Institution:** COMSATS University Islamabad, Department of Computer Science  
**Instructor:** Dr. Muhammad Imran  

## Overview

**ShopPulse** is a cloud-native e-commerce storefront and order-processing platform composed of **three interdependent Python (FastAPI) microservices** backed by a persistent **PostgreSQL 16** database, automated end-to-end with **Jenkins, Docker, DockerHub, Selenium WebDriver, Kubernetes (Minikube), Prometheus, Grafana, and Locust**.

### Microservices Architecture

| Service | Port | Responsibility | Dependencies |
|---|---|---|---|
| `frontend-service` | `8000` (NodePort `30080`) | Web UI & Backend-for-Frontend (BFF) API Gateway; displays live `APP_VERSION`, pod hostname, and service health badges | `catalog-service`, `order-service` |
| `catalog-service` | `8001` (ClusterIP) | Product catalog CRUD, search, and stock management; auto-seeds sample products | `postgres-service` |
| `order-service` | `8002` (ClusterIP) | Order validation, stock deduction via HTTP calls to `catalog-service`, PBKDF2 invoice signing, order analytics, and CPU-scalable compute endpoint | `catalog-service`, `postgres-service` |
| `postgres` | `5432` (ClusterIP) | Relational database persisted via Kubernetes `PersistentVolume` (`postgres-pv`) and `PersistentVolumeClaim` (`postgres-pvc`) | HostPath storage |

All three microservices expose `/health` probes and `/metrics` endpoints instrumented with `prometheus_client` (request count, latency histograms, order count, and cumulative revenue).

## CI/CD Pipeline Stages (`Jenkinsfile`)

1. **Code Fetch** — Pulls source code via GitHub Webhook (`githubPush()`) and logs repository URL, branch, commit SHA, author, and checkout status.
2. **Code Build** — Uses `python:3.12-slim` Docker container as build agent to install dependencies and compile all three microservices; halts pipeline on failure.
3. **Code Unit Testing** — Executes `pytest` unit test suites for all microservices inside Docker agent and publishes JUnit XML results to Jenkins.
4. **Docker Image Creation & Push** — Builds non-root slim Docker images from per-service Dockerfiles, tags with `:build-<N>` and `:latest`, and pushes to DockerHub.
5. **Functional Testing (Selenium)** — Launches newly built Docker images alongside `postgres` and `selenium/standalone-chrome`, runs end-to-end Selenium WebDriver UI tests, publishes JUnit & HTML reports, archives failure screenshots, and blocks deployment if tests fail.
6. **Kubernetes Deployment (Minikube)** — Applies Namespaces, ConfigMap, Secret, PV/PVC, PostgreSQL, microservice Deployments, Services, and HPAs; verifies rollout health and fault-tolerance pod self-healing.
7. **Prometheus & Grafana Monitoring** — Deploys `kube-state-metrics`, Prometheus (scraping app pods, K8s state, and cAdvisor), and Grafana pre-provisioned with the Prometheus datasource and a 10-panel ShopPulse Performance Dashboard.
8. **Cleanup** — Waits a configurable verification delay (`CLEANUP_DELAY_SECONDS`), then automatically removes application Docker containers, local Docker images, Kubernetes app/storage resources, and Prometheus/Grafana monitoring components.

## Repository Structure

```text
shoppulse-devops/
├── Jenkinsfile                    # Complete 8-stage Declarative CI/CD pipeline
├── docker-compose.yml             # Local full-stack Docker Compose setup
├── docker-compose.test.yml        # Ephemeral CI stack + Selenium Chrome for Stage 5
├── SETUP_AND_EXECUTION_GUIDE.md   # Exact step-by-step manual guide for AWS EC2 & screenshots
├── services/
│   ├── catalog-service/           # Product & inventory microservice + Dockerfile + pytest
│   ├── order-service/             # Order & analytics microservice + Dockerfile + pytest
│   └── frontend-service/          # Storefront UI & API gateway + Dockerfile + pytest
├── tests/functional/              # Selenium WebDriver E2E test suite + failure screenshots
├── k8s/                           # Namespace, ConfigMap, Secret, PV/PVC, Deployments, Services, HPA
├── monitoring/                    # kube-state-metrics, Prometheus, & auto-provisioned Grafana
├── load-testing/                  # Locust workload suite & Before/After HPA benchmark script
└── scripts/                       # EC2 setup, port forwarding, HPA/fault/rolling demos, cleanup
```

## Quick Start

Follow the complete step-by-step instructions in [`SETUP_AND_EXECUTION_GUIDE.md`](SETUP_AND_EXECUTION_GUIDE.md) to deploy on AWS EC2, connect GitHub + DockerHub, execute the pipeline, run experiments, and capture screenshots for the `.docx` report.


## Run on Kubernetes (Minikube)

The scheduler runs on Kubernetes with the API, 3 workers, Redis, and PostgreSQL as separate Deployments.

    minikube start --driver=docker
    minikube image build -t job-scheduler:v2 .
    kubectl apply -f k8s/
    kubectl get pods
    kubectl port-forward service/api 8080:8000
    curl -X POST "localhost:8080/jobs?task_name=demo&priority=high"

**What's included (`k8s/`):** Deployments, Services, ConfigMap, Secret, liveness/readiness probes, resource limits, 3 worker replicas, zero-downtime rolling updates.

**Troubleshooting:** see [RUNBOOK.md](RUNBOOK.md) for 4 Kubernetes failures I reproduced and fixed (CrashLoopBackOff, ImagePullBackOff, Service selector mismatch, bad database credentials).

> `k8s/config.yaml` uses a demo password for local use only.

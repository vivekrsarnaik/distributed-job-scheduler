# Kubernetes Troubleshooting Runbook

Failures I reproduced on purpose on my minikube deployment of the Distributed Job Scheduler, how I diagnosed each one, and how I fixed it.

> Note: `k8s/config.yaml` contains a demo password for local use only. In production, secrets would come from a secret manager, never from git.

## Quick triage order
1. `kubectl get pods` - what state is each pod in?
2. `kubectl describe pod <name>` - read the Events at the bottom
3. `kubectl logs <name> --previous` - why did the last run crash?
4. `kubectl get endpoints <service>` - is the Service connected to any pods?

---

## Case 1: CrashLoopBackOff - app started before its database
- **Symptom:** `api` pod in `CrashLoopBackOff` right after first deploy.
- **Diagnose:** `kubectl logs <api-pod> --previous` showed a database connection error. Postgres was not Ready yet.
- **Cause:** the API creates tables at startup, so it crashes if Postgres is not accepting connections.
- **Fix:** wait until Postgres is Ready (readiness probe `pg_isready`), then `kubectl rollout restart deployment api`.
- **Prevent:** retry the DB connection at startup, or add an init container that waits for Postgres.

## Case 2: ErrImageNeverPull / ImagePullBackOff - image tag does not exist
- **Break:** `kubectl set image deployment/api api=job-scheduler:v99`
- **Symptom:** new api pod stuck in `ErrImageNeverPull`; old pod stayed `Running` (rolling update kept the app up).
- **Diagnose:** `kubectl describe pod <new-pod>` -> Events: `Container image "job-scheduler:v99" is not present with pull policy of Never`.
- **Cause:** wrong image tag. With a real registry the same mistake shows `ImagePullBackOff`.
- **Fix:** `kubectl rollout undo deployment/api`, verified with `kubectl rollout status deployment/api`.

## Case 3: Service selector mismatch - pods healthy, requests fail
- **Break:** `kubectl patch service api -p '{"spec":{"selector":{"app":"api-typo"}}}'`
- **Symptom:** all pods `Running`, but `curl http://api:8000/` from inside the cluster failed.
- **Diagnose:** `kubectl get endpoints api` showed `<none>`. `kubectl describe service api` showed `Selector: app=api-typo`, while `kubectl get pods --show-labels` showed `app=api`.
- **Cause:** the Service finds pods by label; the labels did not match, so it had zero endpoints.
- **Fix:** `kubectl apply -f k8s/api.yaml` -> endpoints showed the pod IP (`10.244.0.10:8000`).

## Case 4: Wrong database password - CrashLoopBackOff after a secret change
- **Break:** patched `scheduler-secret` with a wrong password in `DATABASE_URL`, then `kubectl rollout restart deployment api`.
- **Symptom:** new api pod `0/1` and restarting; old pod kept serving.
- **Diagnose:** `kubectl logs <new-pod> --previous` -> `FATAL: password authentication failed for user "vivek"`.
- **Cause:** wrong credentials in the Secret. Note: changing a Secret does not update running pods - env vars are read only at startup.
- **Fix:** `kubectl apply -f k8s/config.yaml` then `kubectl rollout restart deployment api`. New pod `1/1 Running`, 0 restarts.

---

## Lessons
- Rolling updates only remove the old pod after the new one is Ready, so a bad image or bad config did not cause downtime.
- `describe` Events explain scheduling and image problems; `logs --previous` explains app crashes; `get endpoints` explains networking problems.
- Applying a manifest overwrites manual changes (`kubectl scale`, `kubectl patch`), so keep the YAML as the source of truth.

# todos

A very simple todo app (Python standard library, zero dependencies) backed by a
small SQLite database on a Kubernetes PersistentVolumeClaim.

## Run locally

```sh
python3 app.py            # writes ./data/todos.db
DATA_DIR=/tmp/data python3 app.py   # or a custom data dir
# open http://localhost:8080
```

## Build the image

```sh
docker build -t todos:latest .
```

For a local cluster (kind/minikube) load the image in:

```sh
kind load docker-image todos:latest
# or: minikube image load todos:latest
```

## Install the chart

```sh
helm install todos ./chart
```

Access it:

```sh
kubectl port-forward svc/todos 8080:80
# open http://localhost:8080
```

With an ingress instead:

```sh
helm install todos ./chart --set ingress.enabled=true
```

## CI / Release

`.github/workflows/release.yaml` runs on every push to `main` (and manually via
**Actions → Release → Run workflow**). It:

1. Builds the image and pushes to `ghcr.io/<owner>/<repo>` (tags `latest` and `sha-<short>`).
2. Computes the next chart version (`<major>.<minor>.<commit-count>`), sets
   `version` and `appVersion: sha-<short>` in `chart/Chart.yaml`.
3. Lints and packages the chart with `helm package`.
4. Commits the bumped `Chart.yaml` back to `main` (message ends in `[skip ci]`).
5. Pushes the chart to `oci://ghcr.io/<owner>/charts` and attaches the `.tgz` to a
   GitHub Release tagged `todos-<version>`.

Install the published chart:

```sh
helm install todos oci://ghcr.io/<owner>/charts/todos --version <version>
```

No extra secrets are needed — it uses the built-in `GITHUB_TOKEN`. If the default
branch is not `main`, update the branch under `on.push`.

## API

| Method | Path             | Description          |
|--------|------------------|----------------------|
| GET    | `/api/todos`     | List todos           |
| POST   | `/api/todos`     | Create (`{"text"}`)  |
| PATCH  | `/api/todos/{id}`| Update (`{"done"}`)  |
| DELETE | `/api/todos/{id}`| Delete               |
| GET    | `/healthz`       | Liveness             |
| GET    | `/readyz`        | Readiness            |

## Storage

The chart creates a `ReadWriteOnce` PVC (`persistence.enabled`, `persistence.size`,
`persistence.storageClass`) mounted at `/data`, where SQLite keeps `todos.db`.
The pod runs as a non-root user (uid 10001) and writes to that single mount.

Because SQLite is a single-writer file database, keep `replicaCount: 1`. To scale
horizontally you'd swap SQLite for a networked database.

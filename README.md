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

The image is built as a multi-arch manifest (`linux/amd64` + `linux/arm64`), so the
same tag runs on both the cluster and Apple silicon / arm64 machines.

The same job also writes the new image tag into `chart/values.yaml` in that single
release commit, which is what triggers the GitOps deploy below.

## Continuous deployment (Argo CD, same repo)

Argo CD watches `chart/` on `main` and auto-syncs with prune + self-heal.
The `Application` lives in `argocd/application.yaml`.

1. Make the image pullable (GHCR packages are private by default) — either set the
   package to public, or create a pull secret and point the chart at it:

   ```sh
   kubectl -n default create secret docker-registry ghcr-pull \
     --docker-server=ghcr.io --docker-username=<user> --docker-password=<PAT>
   # then: --set imagePullSecret=ghcr-pull  (or set it in values.yaml)
   ```

2. Push `argocd/application.yaml`, then create the app:

   ```sh
   kubectl apply -f argocd/application.yaml
   kubectl -n argocd get applications -w
   ```

3. Verify: `kubectl -n default rollout status deploy/todos`.

Flow: push → image pushed as `sha-<7>` → `values.yaml` tag bumped in the release
commit → Argo syncs within its poll interval → Deployment rolls.

Keep `replicaCount: 1` (SQLite + a `ReadWriteOnce` volume).

### Overriding values

Don't edit `chart/values.yaml` for your own settings — CI rewrites its image `tag`
on every release. Put overrides in `chart/values-argo.yaml` instead; Argo applies it
after the chart defaults (later file wins). While testing you can also do it without
committing:

```sh
argocd app set todos -p resources.limits.memory=256Mi
```

Precedence: `parameters > valuesObject > values > valueFiles > chart values.yaml`.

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

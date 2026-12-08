# Standalone Dex for Argo-managed platforms

Use this directory as an Argo Git/Helm source, **not** a second OpenTofu Helm release. Argo's bundled Dex stays off. Pin the library commit in the Application and supply non-secret consumer values using a second private Git `ref: values` source. The chart intentionally fails to render without an HTTPS issuer, upstream connector and confidential client. For GitHub, specify an allowed `orgs` list. Access to the private values, Application and chart source must be trusted: anyone able to change this Deployment can use its credentials.

The wrapper uses the [official chart](https://charts.dexidp.io) at the version in `Chart.yaml` and `Chart.lock`. The dependency supplies the image and health probes. The profile uses one non-root replica, a read-only root filesystem, a `ClusterIP`, and SQLite with `Recreate` (not HA). It creates **only a Deployment, Service and `dex-config` Secret**. That generated Secret is a serialized **non-secret configuration file**: Argo and Helm can read and display it. Never put actual passwords, client secrets or signing keys in values. Put server credentials only in a separate existing Secret and reference its environment variables. Review other connector types against their own credential and access controls.

## Inputs and prerequisites

- In a dedicated namespace, bootstrap a `dex` ServiceAccount with `automountServiceAccountToken: false` and **no RoleBinding** for it. Dex needs no Kubernetes API access with this storage backend. Don't use the upstream chart's cluster-wide CRD grants.
- Supply an **existing**, backed-up writable PVC named `dex-data`, mounted at `/var/dex` for UID/GID 1001. The chart neither provisions it nor grants storage readiness. Size against the actual namespace budget first. The DB can contain signing keys, refresh tokens and upstream credentials: protect and test backups. A pod restart is not a restore test.
- Provide the `dex-credentials` Secret separately (for example via local SOPS reconciliation). `dex.envFrom` names the Secret; `dex.config` uses connector references such as `$GITHUB_CLIENT_SECRET` and client `secretEnv` such as `ARGOCD_OIDC_CLIENT_SECRET`. Restart the pod after rotating environment-sourced secrets. Keep credentials out of the chart, Git plaintext and OpenTofu.
- Provide a stable DNS name and trusted TLS termination reachable by browsers **and each OIDC client**. No ingress, TLS endpoint, LB, or certificate is created by default. Argo's UI callback and the Dex upstream callback are different registrations. Keep direct kube access and a recovery administrator independent of the IdP.
- Keep this app in a separate project/sync identity scoped to its namespace. Allow the exact library Git and private values repos and the dependency repo `https://charts.dexidp.io`. Do not grant workload projects Secret, CRD, namespace, quota or RBAC administration.

## Versions and offline render

Normally omit `dex.image`. To override only the binary, set `dex.image.tag` **or** `dex.image.digest` (a full `sha256:…`, takes precedence). Roll back via the Application's previous library commit and compatible values; consider database compatibility before a binary downgrade. Don't change an upstream Helm dependency through values: update the chart dependency and lock together, review upstream templates/permissions and update `upstream.sha256` and the expected image in the render test.

The chart archive isn't vendored. Argo repo-server needs egress to fetch the locked Helm dependency. `Chart.lock` pins the version, **not** the archive checksum. For local review, obtain the archive from its official release and run from the library root (requires Helm, Python and PyYAML):

```sh
python3 tests/dex_render.py /path/to/dex-0.26.0.tgz
```

This checks the archive SHA-256, tests the default image and tag/digest overrides, and refuses missing issuer/clients, unrestricted GitHub orgs and invalid digests. It does not pull images or contact Kubernetes. For a private render, copy the wrapper to a scratch directory, put that same verified archive under its `charts/`, then run `helm template dex PATH_TO_COPY -n identity -f PRIVATE_VALUES`. Review the actual diff before publishing an active Application.

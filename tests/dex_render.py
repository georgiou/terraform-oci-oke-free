"""Offline wrapper contract: pass the official downloaded .tgz; never fetch or install."""
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import yaml

CHART = Path(__file__).resolve().parents[1] / 'charts/dex'
archive = Path(sys.argv[1])
sha, filename = (CHART / 'upstream.sha256').read_text().split()
assert archive.name == filename and hashlib.sha256(archive.read_bytes()).hexdigest() == sha
metadata = yaml.safe_load((CHART / 'Chart.yaml').read_text())
assert metadata['dependencies'] == yaml.safe_load((CHART / 'Chart.lock').read_text())['dependencies']
assert filename == f"dex-{metadata['dependencies'][0]['version']}.tgz"
config = {'issuer': 'https://dex.example.invalid',
          'staticClients': [{'id': 'argocd', 'secretEnv': 'ARGOCD_OIDC_CLIENT_SECRET',
                             'redirectURIs': ['https://127.0.0.1:8080/auth/callback']}],
          'connectors': [{'type': 'github', 'id': 'github', 'name': 'GitHub', 'config': {
              'orgs': [{'name': 'fixture', 'teams': ['viewer']}], 'clientID': '$GITHUB_CLIENT_ID',
              'clientSecret': '$GITHUB_CLIENT_SECRET', 'redirectURI': 'https://dex.example.invalid/callback'}}]}
with tempfile.TemporaryDirectory() as tmp:
    chart = Path(tmp) / 'wrapper'
    shutil.copytree(CHART, chart, ignore=shutil.ignore_patterns('charts'))
    (chart / 'charts').mkdir()
    shutil.copyfile(archive, chart / 'charts' / filename)
    def render(values, *args, ok=True):
        p = subprocess.run(['helm', 'template', 'dex', str(chart), '-n', 'identity', '--kube-version', '1.36.4',
                            '-f', '-', *args], input=yaml.safe_dump(values), text=True, capture_output=True,
                           env=dict(os.environ, KUBECONFIG='/dev/null'))
        assert (p.returncode == 0) == ok, p.stderr
        return {d['kind']: d for d in yaml.safe_load_all(p.stdout) if d} if ok else {}
    render({}, ok=False)
    values = {'dex': {'config': config}}
    for override, expected in [((), ':v2.46.0'), (('--set-string', 'dex.image.tag=vTEST'), ':vTEST'),
                               (('--set-string', 'dex.image.tag=ignored', '--set-string', 'dex.image.digest=sha256:' + '1'*64), '@sha256:' + '1'*64)]:
        docs = render(values, *override)
        assert set(docs) == {'Deployment', 'Service', 'Secret'}
        assert all(d['metadata']['namespace'] == 'identity' for d in docs.values())
        assert docs['Service']['spec']['type'] == 'ClusterIP'
        dep = docs['Deployment']['spec']; pod = dep['template']['spec']; c, = pod['containers']
        assert dep['replicas'] == 1 and dep['strategy']['type'] == 'Recreate'
        assert pod['serviceAccountName'] == 'dex' and c['securityContext']['readOnlyRootFilesystem']
        assert c['readinessProbe'] and c['livenessProbe'] and c['resources']['requests']
        assert c['image'] == 'ghcr.io/dexidp/dex' + expected
        assert c['envFrom'] == [{'secretRef': {'name': 'dex-credentials'}}]
        assert any(v.get('persistentVolumeClaim') == {'claimName': 'dex-data'} for v in pod['volumes'])
        assert docs['Secret']['metadata']['name'] == 'dex-config'
        cfg = yaml.safe_load(base64.b64decode(docs['Secret']['data']['config.yaml']))
        assert cfg['connectors'] == config['connectors'] and cfg['staticClients'] == config['staticClients']
        assert cfg['storage']['type'] == 'sqlite3' and cfg['enablePasswordDB'] is False
    render(values, '--set-string', 'dex.image.digest=invalid', ok=False)
    render(values, '--set', 'dex.replicaCount=2', ok=False)
    config['connectors'][0]['config']['orgs'] = []
    render(values, ok=False)
print('Dex offline render, version overrides and failure cases passed')

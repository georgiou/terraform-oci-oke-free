#!/usr/bin/env python3
"""Post-cluster only. Render non-secret module output; never apply OpenTofu here."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys


def run(args, **kwargs):
    return subprocess.run(args, check=True, text=True, **kwargs)


def probe(k, kind, namespace, spec, denial=None):
    obj = dict(apiVersion='v1', kind=kind, metadata=dict(namespace=namespace, generateName='cost-probe-'), spec=spec)
    p = subprocess.run(k + ['create', '--dry-run=server', '-f', '-'], input=json.dumps(obj),
                       text=True, capture_output=True)
    if (denial is None and p.returncode != 0) or (denial and (p.returncode == 0 or denial not in p.stderr)):
        sys.exit(f'Unexpected dry-run result ({kind} in {namespace}): {p.stdout}{p.stderr}')


def verify(k, config):
    def svc(**fields):
        return dict(ports=[dict(port=80)], **fields)

    def pvc(size):
        return dict(accessModes=['ReadWriteOnce'], resources=dict(requests=dict(storage=size)))

    probe(k, 'Service', 'default', svc(type='ClusterIP'))
    probe(k, 'Service', 'default', svc(type='LoadBalancer'), 'oke-no-cloud-loadbalancers')
    for cls in config['allowed_lb_classes']:
        probe(k, 'Service', 'default', svc(type='LoadBalancer', loadBalancerClass=cls))
    for ns, budget in config['storage'].items():
        probe(k, 'PersistentVolumeClaim', ns, pvc(f"{budget['gb'] + 1}G"), 'exceeded quota: oke-app-storage')
    namespaces = json.loads(run(k + ['get', 'namespaces', '-o', 'json'], capture_output=True).stdout)['items']
    for ns in namespaces:
        name = ns['metadata']['name']
        if name not in config['storage'] and ns['status']['phase'] == 'Active':
            probe(k, 'PersistentVolumeClaim', name, pvc('50G'), 'oke-budgeted-pvc-namespaces')
            break
    print('Live workload cost guards match the configuration; server dry-run probes passed.')


def main(mode):
    root = Path(os.environ['CONSUMER_ROOT'])
    # Console evaluates the installed module with the same tfvars/defaults as plan;
    # do not parse HCL, export all outputs, or read the user's entire state as JSON.
    expr = ('base64encode(jsonencode({manifest=module.cluster.workload_cost_guards,'
            'config=module.cluster.settings.workload_cost_guards}))')
    output = run([os.environ.get('TOFU', 'tofu'), '-chdir=stacks/cluster', 'console',
                  f'-var-file={root}/config/settings.tfvars'], cwd=root, input=expr+'\n', stdout=subprocess.PIPE)
    bundle = json.loads(base64.b64decode(json.loads(output.stdout), validate=True))
    manifest = bundle['manifest']
    if not manifest:
        sys.exit('Guards not enabled. Configure cluster.workload_cost_guards; nothing was changed.')
    file = root / '.ci' / 'workload-guards.json'
    if mode == 'render':
        file.parent.mkdir(exist_ok=True)
        file.write_text(json.dumps(manifest, indent=2) + '\n')
        print(f'Review {file} and kubectl diff before installation.')
        return
    ctx = os.environ.get('KUBE_CONTEXT')
    if not ctx:
        sys.exit('Specify KUBE_CONTEXT=<expected OKE context>.')
    k = ['kubectl', '--context', ctx]
    if mode == 'install':
        if not file.exists() or json.loads(file.read_text()) != manifest:
            sys.exit('Missing or stale manifest; render and review again.')
        # Preflight every object/namespace before making writes. Apply quotas
        # first; never widen the PVC allowlist after a failed quota write.
        run(k + ['apply', '--dry-run=server', '-f', '-'], input=json.dumps(manifest))
        for item in manifest['items']:
            run(k + ['apply', '-f', '-'], input=json.dumps(item))
    if mode in ('install', 'check'):
        run(k + ['diff', '-f', '-'], input=json.dumps(manifest))
        verify(k, bundle['config'])


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except (ValueError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(str(err))

"""Local orchestration tests; no cluster, tenancy, or secrets required."""
import base64
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

module = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'scripts/consumer/workload-guards.py'))
main = module['main']


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, CONSUMER_ROOT=tmp.name, KUBE_CONTEXT='test-oke')
        env.start()
        self.addCleanup(env.stop)
        self.calls = []
        self.manifest = {'kind': 'List', 'items': [{'kind': 'ResourceQuota'}, {'kind': 'ValidatingAdmissionPolicy'}]}
        self.fail_quota = False
        self.bundle = {'manifest': self.manifest, 'config': {'allowed_lb_classes': [], 'storage': {}}}

        def run(args, **kw):
            if args[0] != 'kubectl':
                data = base64.b64encode(json.dumps(self.bundle).encode()).decode()
                return subprocess.CompletedProcess(args, 0, json.dumps(data))
            self.assertEqual(args[1:3], ['--context', 'test-oke'])
            self.calls.append((args[3:], kw.get('input')))
            if self.fail_quota and args[3:] == ['apply', '-f', '-']:
                raise subprocess.CalledProcessError(1, args)

        mocks = patch.dict(main.__globals__, run=run, verify=lambda *_: self.calls.append(('verify', None)))
        mocks.start()
        self.addCleanup(mocks.stop)

    def test_refuse_missing_or_stale_review(self):
        with self.assertRaisesRegex(SystemExit, 'stale'):
            main('install')
        main('render')
        self.manifest['items'].reverse()
        with self.assertRaisesRegex(SystemExit, 'stale'):
            main('install')
        self.assertFalse(self.calls)

    def test_review_apply_then_verify(self):
        main('render')
        self.assertFalse(self.calls)
        main('install')
        self.assertIn('--dry-run=server', self.calls[0][0])
        self.assertEqual([json.loads(body) for _, body in self.calls[1:3]], self.manifest['items'])
        self.assertEqual([s[0] for s in self.calls[-2:]], [['diff', '-f', '-'], 'verify'])

    def test_quota_failure_stops_before_policy_write(self):
        main('render')
        self.fail_quota = True
        with self.assertRaises(subprocess.CalledProcessError):
            main('install')
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(json.loads(self.calls[-1][1])['kind'], 'ResourceQuota')

    def test_opt_out_or_missing_context_never_writes(self):
        with patch.dict(os.environ, KUBE_CONTEXT=''):
            with self.assertRaisesRegex(SystemExit, 'KUBE_CONTEXT'):
                main('install')
        self.bundle['manifest'] = None
        with self.assertRaisesRegex(SystemExit, 'not enabled'):
            main('install')
        self.assertFalse(self.calls)


if __name__ == '__main__':
    unittest.main()

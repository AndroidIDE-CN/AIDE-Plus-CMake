from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from packager.failures import diagnostic, reconcile, sync_issues
from packager.upstream import plan, select


class FailureTests(unittest.TestCase):
    @patch('packager.upstream.download')
    @patch('packager.upstream.releases')
    def test_manual_retry_respects_holds(self, releases, download):
        download.return_value.read_bytes.return_value = '<repo><remotePackage path="cmake;3.6.0"/></repo>'
        releases.side_effect = [[], [dict(tag_name='v'+v, prerelease=False) for v in ('4.1.9','4.1.8')]]
        failures = {'4.1.9': {'attempts': 3}, '4.1.8': {'attempts': 1}}
        with patch('packager.upstream.json.loads', return_value=failures):
            self.assertEqual(plan('', False, True), ['4.1.8'])
        with self.assertRaises(ValueError):
            plan('4.1.9', False, True)

    def test_failures_delay_dedup_hold_and_recovery(self):
        v = '4.0.1'
        start = datetime(2026, 12, 15, tzinfo=timezone.utc)
        job = dict(name=f'package ({v}) / smoke', conclusion='failure', html_url='job', steps=[], id=1)
        releases = [dict(tag_name='v'+v, prerelease=False)]
        state = {}
        for n in (1, 2, 3):
            now = start + timedelta(days=n)
            job['completed_at'] = now.isoformat()
            with patch('packager.failures.diagnostic', return_value='smoke failed'):
                for _ in range(2):
                    reconcile(state, [v], set(), [job], f'run/{n}')
            self.assertEqual(state[v]['attempts'], n)
            self.assertEqual(select(releases, set(), failures=state, now=now+timedelta(hours=23)), [])
            self.assertEqual(select(releases, set(), failures=state, now=now+timedelta(days=1)),
                             [v] if n < 3 else [])
        self.assertEqual(state[v]['status'], 'manual')
        reconcile(state, [v], set(), [], 'rerun-index')
        self.assertEqual(state[v]['attempts'], 3)
        job.update(name=f'package ({v}) / publish', conclusion='success')
        self.assertEqual(reconcile(state, [v], {v}, [job], 'fixed'), {})

    @patch('packager.failures.subprocess.run')
    def test_error_summary(self, run):
        run.return_value.returncode = 0
        run.return_value.stderr = b''
        run.return_value.stdout = b'CMake Error at CMakeLists.txt:12\n  iconv is required\n'
        self.assertIn('iconv is required', diagnostic(dict(id=1, steps=[], name='Build', conclusion='failure')))
        run.return_value.stdout = b'HTTP 403: Resource not accessible by integration\n##[error]exit code 1'
        self.assertIn('HTTP 403', diagnostic(dict(id=1, steps=[], name='Publish', conclusion='failure')))
        run.return_value.stdout = b'FAILED: cmake\nfile.c:10: error: undeclared identifier\n'
        self.assertIn('undeclared identifier', diagnostic(dict(id=1, steps=[], name='Build', conclusion='failure')))

    @patch('packager.failures.write')
    @patch('packager.failures.pages')
    def test_issue_create_comment_once_close(self, pages, write):
        state = {'4.0.1': dict(status='manual', attempts=3, reason='compile error', run='run/3', job='job')}
        pages.return_value = []
        sync_issues(state, set())
        self.assertEqual([c.args for c in write.call_args_list], [('POST', 'labels'), ('POST', 'issues')])
        issue = dict(write.call_args.kwargs, number=42, state='open', user={'login': 'github-actions[bot]'})
        write.reset_mock()
        pages.side_effect = lambda path: ([issue] if path.startswith('issues?') else
                                          [{'name': 'build-failure'}] if path.startswith('labels?') else [])
        sync_issues(state, set())
        write.assert_not_called()
        state['4.0.1']['run'] = 'run/4'
        sync_issues(state, set())
        self.assertEqual(write.call_args.args, ('POST', 'issues/42/comments'))
        sync_issues({}, {'4.0.1'})
        self.assertEqual(write.call_args.args, ('PATCH', 'issues/42'))
        self.assertEqual(write.call_args.kwargs['state'], 'closed')

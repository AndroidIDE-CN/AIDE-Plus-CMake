"""Reconcile a release run with the verified index and version-specific issues."""
import json
import os
import re
import subprocess

from .upstream import MAX_ATTEMPTS, REPO, ROOT, api, key

STATE = ROOT/'failed.json'
LABEL = 'build-failure'
WEB = f'https://github.com/{REPO}'


def diagnostic(job):
    step = next((s['name'] for s in job['steps'] if s['conclusion'] == 'failure'), job['name'])
    reason = f"{step} ({job['conclusion']})"
    # Logs may have expired or be unavailable for runner setup failures.
    path = f"repos/{REPO}/actions/jobs/{job['id']}/logs"
    result = subprocess.run(['gh', 'api', path], capture_output=True)
    if b'--allow-escape-sequences' in result.stderr:
        result = subprocess.run(['gh', 'api', path, '--allow-escape-sequences'], capture_output=True)
    if result.returncode:
        return reason
    log = re.sub(r'\x1b\[[0-9;]*m', '', result.stdout.decode('utf-8', errors='replace'))
    lines = [re.sub(r'^\d{4}-\S+\s+', '', line) for line in log.splitlines()]
    fallback = ''
    for i, line in enumerate(lines):
        if line.startswith(('##[error]', 'FAILED: ')):
            fallback = fallback or line
        elif re.search(r'error: |CMake Error|^curl: \(|^HTTP [45][0-9]{2}|undefined symbol:', line, re.I):
            if 'CMake Error' in line and i+1 < len(lines):
                line += ' ' + lines[i+1]
            fallback = line
            break
    return reason + ' — ' + ' '.join(fallback.split())[:350] if fallback else reason


def reconcile(state, versions, published, jobs, run):
    for version in versions:
        key(version)
        prefix = f'package ({version}) / '
        tasks = [j for j in jobs if j['name'].startswith(prefix)]
        if version in published and any(j['name'] == prefix+'publish' and j['conclusion'] == 'success'
                                        for j in tasks):
            state.pop(version, None)
            continue
        job = next((j for j in tasks if j['conclusion'] not in ('success', 'skipped')), None)
        if not job:
            # Re-running just the index or a subset of jobs is not a new build attempt.
            if not tasks or version in published:
                continue
            job = tasks[-1]
        previous = state.get(version, {})
        if previous.get('run') == run:
            continue
        attempts = previous.get('attempts', 0) + 1
        state[version] = dict(attempts=attempts, lastFailure=job['completed_at'], run=run,
                              job=job['html_url'], reason=diagnostic(job),
                              status='manual' if attempts >= MAX_ATTEMPTS else 'retry')
    return state


def update_failures():
    run_id, attempt = os.environ['GITHUB_RUN_ID'], os.environ['GITHUB_RUN_ATTEMPT']
    run = f'{WEB}/actions/runs/{run_id}/attempts/{attempt}'
    versions = json.loads(os.environ['VERSIONS'])
    if not versions:
        return
    # At most 20 versions x 3 jobs plus the controller jobs.
    result = api(f'{REPO}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100')
    if result['total_count'] > len(result['jobs']):
        raise ValueError('Incomplete run job list')
    published = {p['version'] for p in json.loads((ROOT/'index.json').read_bytes())['packages']}
    state = reconcile(json.loads(STATE.read_bytes()), versions, published, result['jobs'], run)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True)+'\n', encoding='utf-8')


def write(method, endpoint, **data):
    subprocess.run(['gh', 'api', '--silent', '--method', method, f'repos/{REPO}/{endpoint}',
                    '--input', '-'], input=json.dumps(data), text=True, check=True)


def pages(path):
    page = 1
    while True:
        items = api(f'{REPO}/{path}&per_page=100&page={page}')
        yield from items
        if len(items) < 100:
            return
        page += 1


def sync_issues(state, published):
    manual = {v: f for v, f in state.items() if f['status'] == 'manual'}
    issues = {}
    for issue in pages(f'issues?labels={LABEL}&state=all'):
        match = re.fullmatch(r'\[build-failure\] CMake ([0-9]+\.[0-9]+\.[0-9]+)', issue['title'])
        if match and 'pull_request' not in issue and issue['user']['login'] == 'github-actions[bot]':
            issues[match[1]] = issue
    if manual and not any(label['name'] == LABEL for label in pages('labels?')):
        write('POST', 'labels', name=LABEL, color='b60205')
    for v, failure in manual.items():
        key(v)
        marker = failure['run']
        reason = failure['reason'].replace('`', "'").replace('@', '＠')
        body = (f"{failure['attempts']} failed attempts. [Run]({marker}) · [Job]({failure['job']})\n\n"
                f"`{reason}`\n\nAfter fixing, dispatch `release.yml` with `version={v}`.")
        if v not in issues:
            write('POST', 'issues', title=f'[{LABEL}] CMake {v}', labels=[LABEL], body=body)
            continue
        issue = issues[v]
        path = f"issues/{issue['number']}"
        if marker in (issue['body'] or '') or any(marker in (c['body'] or '') for c in pages(path+'/comments?')):
            continue
        if issue['state'] == 'closed':
            write('PATCH', path, state='open')
        write('POST', path+'/comments', body=body)
    for v, issue in issues.items():
        if v in published and v not in state and issue['state'] == 'open':
            write('PATCH', f"issues/{issue['number']}", state='closed', state_reason='completed')


def update_issues():
    published = {p['version'] for p in json.loads((ROOT/'index.json').read_bytes())['packages']}
    sync_issues(json.loads(STATE.read_bytes()), published)

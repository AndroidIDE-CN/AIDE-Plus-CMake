"""Check the actual archive on an arm64 Linux runner with Android userspace."""
import platform
import tarfile
import tempfile
from pathlib import Path
from .build import run
from .index import filename, verify_output
from .upstream import ROOT, key

IMAGE = 'termux/termux-docker@sha256:79a8f193dbe58ff951313341e5951588183b3a48debc082395939fdf415f2f32'


def smoke(folder, v):
    p = verify_output(folder, v)
    if platform.machine() != 'aarch64':
        raise ValueError('Native arm64 runner required')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/p['archiveRoot']
        with tarfile.open(folder/filename(v), 'r:xz') as tar:
            members = tar.getmembers()
            if (any(m.name.split('/')[0] != root.name or not (m.isfile() or m.isdir()) for m in members)
                    or sum(m.size for m in members if m.isfile()) != p['expandedSize']):
                raise ValueError('Invalid layout or expanded size')
            tar.extractall(tmp, filter='data')
        # cmStateSnapshot::SetDefaultDefinitions checks __ANDROID__ since 3.17.
        host = 'Linux' if key(v) < (3, 17, 0) else 'Android'
        # The image normally uses su to become the owner of the Termux home.
        run('docker', 'run', '--rm', '--network=none', '--cap-drop=ALL', '--user', '1000:1000',
            '--entrypoint', '/system/bin/sh',
            '-v', f'{root}:/pkg:ro', '-v', f'{ROOT}/scripts/smoke.sh:/smoke.sh:ro',
            IMAGE, '/smoke.sh', v, p['ninja'], host)

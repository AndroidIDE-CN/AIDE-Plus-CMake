"""Deterministic, single-root installer archives."""
import tarfile


def make_archive(root, output):
    if not root.is_dir() or root.is_symlink():
        raise ValueError('expected a directory')
    expanded = 0
    with tarfile.open(output, 'w:xz', preset=6, format=tarfile.GNU_FORMAT) as tar:
        for path in [root, *sorted(root.rglob('*'))]:
            name = path.relative_to(root.parent).as_posix()
            info = tarfile.TarInfo(name)
            if path.is_symlink() or not (path.is_file() or path.is_dir()):
                raise ValueError(f'unsupported member: {name}')
            if path.is_dir():
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                tar.addfile(info)
            else:
                info.mode = 0o755 if path.parent == root/'bin' else 0o644
                info.size = path.stat().st_size
                expanded += info.size
                with path.open('rb') as f:
                    tar.addfile(info, f)
    return expanded

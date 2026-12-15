import argparse
import json
import os
from pathlib import Path
from .failures import update_failures, update_issues
from .index import check, make_index, notes, verify_output
from .package import build
from .smoke import smoke
from .upstream import plan


def main():
    parser = argparse.ArgumentParser(prog='python -m packager')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--version', default='')
    p.add_argument('--force', action='store_true')
    p.add_argument('--retry-failed', action='store_true')
    sub.add_parser('index')
    sub.add_parser('check')
    sub.add_parser('failures')
    sub.add_parser('issues')
    for command in ('build', 'smoke', 'verify'):
        p = sub.add_parser(command)
        p.add_argument('version')
        p.add_argument('--out', type=Path, default=Path('out'))
        if command == 'build':
            p.add_argument('--ndk', type=Path)
            p.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    if args.command == 'plan':
        versions = json.dumps(plan(args.version, args.force, args.retry_failed))
        print(versions)
        if 'GITHUB_OUTPUT' in os.environ:
            with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
                print('versions='+versions, file=out)
    elif args.command == 'build':
        build(args.version, args.out, args.ndk, args.jobs)
    elif args.command == 'verify':
        print(notes(verify_output(args.out, args.version)))
    elif args.command == 'smoke':
        smoke(args.out, args.version)
    elif args.command == 'index':
        make_index()
    elif args.command == 'failures':
        update_failures()
    elif args.command == 'issues':
        update_issues()
    else:
        index = json.loads(Path('index.json').read_text())
        check(index)
        print(f"index.json OK: {len(index['packages'])} packages")


if __name__ == '__main__':
    main()

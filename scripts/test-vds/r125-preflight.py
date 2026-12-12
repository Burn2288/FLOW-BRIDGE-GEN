"""CLI wrapper for R1-25 VDS preflight checks (read-only, secret-scrubbed)."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_ROOT = _REPO_ROOT / 'src'
for _path in (str(_SRC_ROOT), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from elevenbot.r125_vds_prep import scrub_secrets, validate_vds_preflight
from elevenbot.runtime_config import parse_env_file


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Run R1-25 VDS preflight validation.')
    parser.add_argument('--source-head', default='')
    parser.add_argument('--source-tree', default='')
    parser.add_argument('--manifest', type=Path, default=None, help='JSON manifest with source_head/source_tree')
    parser.add_argument('--env-file', type=Path, default=None, help='Optional .env file to validate')
    parser.add_argument('--env', action='append', default=[], metavar='KEY=VALUE', help='Inline env key=value')
    parser.add_argument('--free-bytes', type=int, default=None)
    parser.add_argument('--disk-path', type=Path, default=None, help='Path for shutil.disk_usage free bytes')
    parser.add_argument('--image-size', type=int, default=0)
    parser.add_argument('--db-size', type=int, default=0)
    parser.add_argument('--archive-size', type=int, default=0)
    parser.add_argument('--port-binding', action='append', default=[], help='Port binding to verify loopback-only')
    parser.add_argument('--migrations-dir', type=Path, default=None)
    parser.add_argument('--prev-env-digest', default=None)
    parser.add_argument('--new-env-digest', default=None)
    parser.add_argument('--command', action='append', default=[], help='Planned command to check for destructive ops')
    parser.add_argument('--json', action='store_true', dest='as_json', help='Emit JSON output')
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        source_head = args.source_head
        source_tree = args.source_tree
        if args.manifest is not None:
            manifest_data = json.loads(args.manifest.read_text(encoding='utf-8'))
            if not source_head:
                source_head = str(manifest_data.get('source_head', ''))
            if not source_tree:
                source_tree = str(manifest_data.get('source_tree', ''))

        env_vars: dict[str, str] = {}
        if args.env_file is not None:
            env_vars.update(parse_env_file(args.env_file))
        for item in args.env:
            key, sep, value = item.partition('=')
            if not sep or not key.strip():
                raise ValueError('Invalid --env entry; expected KEY=VALUE')
            env_vars[key.strip()] = value
        if args.env_file is None and not args.env:
            for key in ('TELEGRAM_BOT_TOKEN', 'DATABASE_URL', 'MINIAPP_URL', 'ADMIN_MINIAPP_URL', 'SESSION_SECRET'):
                if key in os.environ:
                    env_vars[key] = os.environ[key]

        if args.free_bytes is not None:
            free_bytes = args.free_bytes
        elif args.disk_path is not None:
            free_bytes = shutil.disk_usage(args.disk_path).free
        else:
            raise ValueError('Either --free-bytes or --disk-path is required')

        result = validate_vds_preflight(
            source_head=source_head,
            source_tree=source_tree,
            env_vars=env_vars,
            free_bytes=free_bytes,
            image_size=args.image_size,
            db_size=args.db_size,
            archive_size=args.archive_size,
            port_bindings=args.port_binding,
            migrations_dir=args.migrations_dir,
            prev_env_digest=args.prev_env_digest,
            new_env_digest=args.new_env_digest,
            commands=args.command,
        )
        if args.as_json:
            print(json.dumps(result))
        else:
            print(f"status={result['status']} ok={result['ok']} recreate_required={result['recreate_required']}")
            for err in result['errors']:
                print(f'ERROR: {err}')
        return 0 if result['ok'] else 1
    except Exception as exc:
        err_payload = {
            'ok': False,
            'status': 'FAIL',
            'errors': [scrub_secrets(f'{type(exc).__name__}: {exc}')],
        }
        if args.as_json:
            print(json.dumps(err_payload))
        else:
            print(f"status=FAIL ok=False error={err_payload['errors'][0]}")
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

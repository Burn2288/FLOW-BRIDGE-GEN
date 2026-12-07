"""CLI wrapper for isolated disposable synthetic_restore_drill (PREP_ONLY, 0/5 formal R1-25 criteria)."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC_ROOT = _REPO_ROOT / 'src'
for _path in (str(_SRC_ROOT), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from elevenbot.r125_vds_prep import (
    run_synthetic_restore_drill,
    scrub_secrets,
    verify_backup_manifest,
)
from scripts.disposable_test_db import require_disposable_dsn


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Run isolated disposable synthetic_restore_drill (never counts as actual VDS drill).'
    )
    parser.add_argument('--source-dsn', default=None, help='Disposable TEST database DSN (defaults to env guard)')
    parser.add_argument('--work-dir', type=Path, default=None, help='Isolated working directory for backup/restore')
    parser.add_argument('--media-dir', type=Path, default=None, help='Optional media directory to include in drill')
    parser.add_argument('--catalogue-path', type=Path, default=None, help='Optional catalogue JSON file')
    parser.add_argument('--schema', default=None, help='Target PostgreSQL schema name (defaults to public)')
    parser.add_argument('--verify-manifest', type=Path, default=None, help='Verify an existing backup_dir manifest only')
    parser.add_argument('--json', action='store_true', dest='as_json', help='Emit JSON output')
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        if args.verify_manifest is not None:
            manifest = verify_backup_manifest(args.verify_manifest)
            result = {
                'ok': True,
                'status': 'MANIFEST_VERIFIED',
                'classification': 'synthetic_restore_drill',
                'actual_vds_backup_restore_drill': 'NOT_RUN',
                'formal_r125_acceptance': 'PREP_ONLY_0_OF_5',
                'file_count': len(manifest.get('files', {})),
                'dump_sha256': manifest.get('dump_sha256'),
            }
        else:
            if args.work_dir is None:
                raise ValueError('--work-dir is required for synthetic_restore_drill')
            source_dsn = args.source_dsn if args.source_dsn is not None else require_disposable_dsn(os.environ)
            result = asyncio.run(
                run_synthetic_restore_drill(
                    source_dsn,
                    work_dir=args.work_dir,
                    media_dir=args.media_dir,
                    catalogue_path=args.catalogue_path,
                    schema=args.schema,
                )
            )
        if args.as_json:
            print(json.dumps(result))
        else:
            print(
                f"status={result['status']} classification={result['classification']} "
                f"actual_vds_backup_restore_drill={result['actual_vds_backup_restore_drill']} "
                f"formal_r125_acceptance={result['formal_r125_acceptance']}"
            )
        return 0
    except Exception as exc:
        payload = {
            'ok': False,
            'status': 'SYNTHETIC_RESTORE_DRILL_FAILED',
            'classification': 'synthetic_restore_drill',
            'actual_vds_backup_restore_drill': 'NOT_RUN',
            'formal_r125_acceptance': 'PREP_ONLY_0_OF_5',
            'error_type': type(exc).__name__,
            'error': scrub_secrets(str(exc)),
        }
        if args.as_json:
            print(json.dumps(payload))
        else:
            print(f"status=SYNTHETIC_RESTORE_DRILL_FAILED error={payload['error']}")
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

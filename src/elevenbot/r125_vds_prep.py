"""R1-25 independent prep tooling: preflight checks and disposable synthetic restore drill.

This module provides pre-deploy validation helpers and an isolated disposable
``synthetic_restore_drill`` runner. The disposable drill proves the backup/restore
mechanism in an isolated test contour only and NEVER counts as
``actual_vds_backup_restore_drill`` or formal R1-25 acceptance.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote, urlsplit
import uuid

import asyncpg

_REPO_ROOT = Path(__file__).resolve().parents[2]

_SHA40_RE = re.compile(r'^[0-9a-f]{40}$')
_MIGRATION_FILE_RE = re.compile(r'^(\d{3})_[A-Za-z0-9_.-]+\.sql$')
_SCHEMA_NAME_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')

_REQUIRED_ENV_KEYS = (
    'TELEGRAM_BOT_TOKEN',
    'DATABASE_URL',
    'MINIAPP_URL',
    'ADMIN_MINIAPP_URL',
    'SESSION_SECRET',
)

# Scrubbing order matters: DSN credentials and KEY=value assignments first,
# then standalone Bearer / bot-token / sk- patterns.
_SCRUB_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r'([a-zA-Z][a-zA-Z0-9+.-]*://)[^/\s:@]+:[^@\s]+@'),
        r'\1[redacted]@',
    ),
    (
        re.compile(
            r'(?i)\b([A-Z0-9_]*(?:SECRET|PASSWORD|TOKEN|API_KEY|PRIVATE_KEY|PASS))'
            r'[ \t]*=[ \t]*(?:"[^"\r\n]*"|\'[^\'\r\n]*\'|[^\s,;]+)'
        ),
        r'\1=[redacted]',
    ),
    (
        re.compile(r'(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+'),
        'Bearer [redacted]',
    ),
    (
        re.compile(r'\b(?:bot)?\d{5,16}:[A-Za-z0-9_-]{16,}\b'),
        '[redacted]',
    ),
    (
        re.compile(r'\bsk-[A-Za-z0-9_-]{4,}\b'),
        '[redacted]',
    ),
)

_FORBIDDEN_COMMAND_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        'down -v',
        re.compile(r'(?i)(?:^|\s)down\b[^\r\n]*?(?:\s-v(?:\s|$)|--volumes\b)'),
    ),
    (
        'docker system prune -a',
        re.compile(r'(?i)\bdocker\s+system\s+prune\b[^\r\n]*?(?:--all\b|\s-[a-zA-Z]*a[a-zA-Z]*(?:\s|$))'),
    ),
    (
        'docker volume prune',
        re.compile(r'(?i)\bdocker\s+volume\s+prune\b'),
    ),
)

_GIB_4 = 4 * 1024**3
_MIB_512 = 512 * 1024**2


def scrub_secrets(text: str) -> str:
    """Redact bot tokens, DSN credentials, Bearer tokens, sk- keys, and SECRET/PASSWORD/TOKEN values."""
    cleaned = text if isinstance(text, str) else str(text)
    for pattern, replacement in _SCRUB_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def validate_release_shas(source_head: str, source_tree: str) -> tuple[str, str]:
    """Require strict 40-char lowercase hexadecimal Git SHA-1 strings for head and tree."""
    if (
        not isinstance(source_head, str)
        or not isinstance(source_tree, str)
        or not _SHA40_RE.fullmatch(source_head)
        or not _SHA40_RE.fullmatch(source_tree)
    ):
        raise ValueError('INVALID_RELEASE_SHA: source_head and source_tree must be 40-char lowercase hex')
    return source_head, source_tree


def detect_forbidden_commands(commands: Iterable[str]) -> list[str]:
    """Return FORBIDDEN_DESTRUCTIVE_OP findings for destructive docker/compose commands."""
    findings: list[str] = []
    for raw in commands:
        cmd = str(raw)
        for label, pattern in _FORBIDDEN_COMMAND_PATTERNS:
            if pattern.search(cmd):
                findings.append(scrub_secrets(f'FORBIDDEN_DESTRUCTIVE_OP: {label} detected in "{cmd.strip()}"'))
    return findings


def _require_non_negative_int(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f'{name} must be a non-negative integer')
    return value


def compute_stage_budget_bytes(image_size: int, db_size: int, archive_size: int) -> int:
    """Compute required stage free space: max(4 GiB, 3*image + 2*db + 2*archive + 512 MiB)."""
    img = _require_non_negative_int('image_size', image_size)
    db = _require_non_negative_int('db_size', db_size)
    arch = _require_non_negative_int('archive_size', archive_size)
    return max(_GIB_4, 3 * img + 2 * db + 2 * arch + _MIB_512)


def compute_backup_budget_bytes(db_size: int) -> int:
    """Compute required pre-cutover backup free space: 2*db + 512 MiB."""
    db = _require_non_negative_int('db_size', db_size)
    return 2 * db + _MIB_512


def _normalized_https_origin(value: str) -> tuple[str, str, int]:
    if not isinstance(value, str) or not value or any(ch.isspace() for ch in value):
        raise ValueError('empty or whitespace URL')
    parsed = urlsplit(value)
    if (
        parsed.scheme != 'https'
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise ValueError('must be an HTTPS URL without credentials or fragment')
    return (parsed.scheme.lower(), parsed.hostname.lower(), parsed.port or 443)


def _is_loopback_port_binding(binding: str) -> bool:
    s = str(binding).strip()
    if not s:
        return False
    if s.startswith('['):
        end = s.find(']')
        if end <= 1:
            return False
        host = s[1:end]
        rest = s[end + 1:]
        if not rest.startswith(':'):
            return False
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False
    if s.startswith('::1:'):
        return True
    if s.startswith('::') or s.startswith('*:'):
        return False
    if ':' not in s:
        return False
    host, _, rest = s.partition(':')
    if not host or not rest:
        return False
    if host.lower() == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _validate_migrations_order(migrations_dir: Path | str) -> list[str]:
    errors: list[str] = []
    root = Path(migrations_dir)
    if not root.is_dir():
        return [f'MIGRATIONS_DIR_MISSING: {root}']
    files = sorted(p.name for p in root.glob('*.sql') if p.is_file())
    if not files:
        return [f'MIGRATIONS_DIR_EMPTY: {root}']
    parsed: list[tuple[int, str]] = []
    for name in files:
        match = _MIGRATION_FILE_RE.fullmatch(name)
        if not match:
            errors.append(f'INVALID_MIGRATION_FILENAME: {name}')
            continue
        num = int(match.group(1))
        if not 1 <= num <= 87:
            errors.append(f'MIGRATION_ORDER_OUT_OF_RANGE: {name} (expected 001..087)')
        parsed.append((num, name))
    nums = [num for num, _ in parsed]
    if 85 not in nums or 86 not in nums:
        errors.append('MIGRATION_ORDER_INVALID: both 085 and 086 migrations are required')
    else:
        last_085 = max(idx for idx, (num, _) in enumerate(parsed) if num == 85)
        first_086 = min(idx for idx, (num, _) in enumerate(parsed) if num == 86)
        if last_085 >= first_086:
            errors.append('MIGRATION_ORDER_INVALID: 085 must precede 086')
    for idx in range(1, len(nums)):
        if nums[idx] < nums[idx - 1]:
            errors.append(f'MIGRATION_ORDER_INVALID: {parsed[idx - 1][1]} precedes {parsed[idx][1]}')
    return errors


def validate_vds_preflight(
    *,
    source_head: str,
    source_tree: str,
    env_vars: Mapping[str, str],
    free_bytes: int,
    image_size: int,
    db_size: int,
    archive_size: int,
    port_bindings: Iterable[str] = (),
    migrations_dir: Path | str | None = None,
    prev_env_digest: str | None = None,
    new_env_digest: str | None = None,
    commands: Iterable[str] = (),
) -> dict[str, object]:
    """Run non-destructive preflight checks and return a secret-scrubbed report."""
    errors: list[str] = []

    try:
        validate_release_shas(source_head, source_tree)
    except ValueError as exc:
        errors.append(str(exc))

    errors.extend(detect_forbidden_commands(commands))

    for key in _REQUIRED_ENV_KEYS:
        val = env_vars.get(key)
        if not isinstance(val, str) or not val.strip():
            errors.append(f'MISSING_REQUIRED_ENV: {key}')

    origins: dict[str, tuple[str, str, int]] = {}
    for key in ('MINIAPP_URL', 'ADMIN_MINIAPP_URL'):
        raw_url = env_vars.get(key, '')
        if isinstance(raw_url, str) and raw_url.strip():
            try:
                origins[key] = _normalized_https_origin(raw_url.strip())
            except ValueError as exc:
                errors.append(f'INVALID_HTTPS_URL: {key} ({exc})')

    if (
        'MINIAPP_URL' in origins
        and 'ADMIN_MINIAPP_URL' in origins
        and origins['MINIAPP_URL'] == origins['ADMIN_MINIAPP_URL']
    ):
        errors.append('MINIAPP_ORIGIN_CONFLICT: MINIAPP_URL and ADMIN_MINIAPP_URL must have distinct origins')

    for binding in port_bindings:
        if not _is_loopback_port_binding(binding):
            errors.append(f'NON_LOOPBACK_PORT_BINDING: {binding}')

    if migrations_dir is not None:
        errors.extend(_validate_migrations_order(migrations_dir))

    stage_required = compute_stage_budget_bytes(image_size, db_size, archive_size)
    backup_required = compute_backup_budget_bytes(db_size)
    if isinstance(free_bytes, bool) or not isinstance(free_bytes, int) or free_bytes < 0:
        errors.append('INVALID_DISK_FREE_BYTES: free_bytes must be a non-negative integer')
    else:
        if free_bytes < stage_required:
            errors.append(f'STAGE_SPACE_INSUFFICIENT: free={free_bytes} required={stage_required}')
        if free_bytes < backup_required:
            errors.append(f'BACKUP_SPACE_INSUFFICIENT: free={free_bytes} required={backup_required}')

    recreate_required = (
        prev_env_digest is not None
        and new_env_digest is not None
        and prev_env_digest != new_env_digest
    )

    safe_errors = [scrub_secrets(err) for err in errors]
    ok = not safe_errors
    return {
        'ok': ok,
        'status': 'PASS' if ok else 'FAIL',
        'errors': safe_errors,
        'recreate_required': recreate_required,
        'stage_required_bytes': stage_required,
        'backup_required_bytes': backup_required,
    }


def rollback_compatibility_decision(*, schema_changed: bool, new_writes_occurred: bool) -> str:
    """Decide whether image-only rollback is safe or full backup restore is mandatory."""
    if schema_changed and new_writes_occurred:
        return 'STOP_AND_RESTORE_FROM_BACKUP'
    return 'COMPATIBLE_IMAGE_ROLLBACK'


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def compute_dir_manifest(root_dir: Path | str) -> dict[str, str]:
    """Compute a deterministic mapping of relative POSIX paths -> SHA-256 hex digests."""
    root = Path(root_dir)
    if root.is_symlink():
        raise ValueError(f'Symlink root forbidden: {root}')
    if not root.is_dir():
        raise FileNotFoundError(f'Directory not found: {root}')
    resolved_root = root.resolve()
    manifest: dict[str, str] = {}
    for entry in sorted(resolved_root.rglob('*'), key=lambda p: p.relative_to(resolved_root).as_posix()):
        if entry.is_symlink():
            raise ValueError(f'Symlink entry forbidden: {entry.relative_to(resolved_root).as_posix()}')
        if entry.is_file():
            if not entry.resolve().is_relative_to(resolved_root):
                raise ValueError('Path escapes root directory')
            manifest[entry.relative_to(resolved_root).as_posix()] = _sha256_file(entry)
    return manifest


def _validate_schema_name(schema_name: str) -> str:
    if not isinstance(schema_name, str) or not _SCHEMA_NAME_RE.fullmatch(schema_name):
        raise ValueError(f'INVALID_SCHEMA_NAME: {schema_name!r}')
    return schema_name


async def _collect_table_hashes(
    conn: asyncpg.Connection,
    schema_name: str = 'public',
) -> dict[str, dict[str, object]]:
    validated_schema = _validate_schema_name(schema_name)
    quoted_schema = '"' + validated_schema.replace('"', '""') + '"'
    await conn.execute("SET LOCAL TIME ZONE 'UTC'")
    table_rows = await conn.fetch(
        """
        SELECT c.relname
        FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = $1 AND c.relkind = 'r'
        ORDER BY c.relname
        """,
        validated_schema,
    )
    result: dict[str, dict[str, object]] = {}
    for rec in table_rows:
        table_name = rec['relname']
        quoted_table = '"' + table_name.replace('"', '""') + '"'
        rows = await conn.fetch(f'SELECT to_jsonb(t)::text AS row_json FROM {quoted_schema}.{quoted_table} t')
        row_hashes = sorted(
            hashlib.sha256(row['row_json'].encode('utf-8')).hexdigest()
            for row in rows
        )
        combined = '\n'.join(row_hashes).encode('utf-8') if row_hashes else b''
        result[table_name] = {
            'rows': len(row_hashes),
            'sha256': hashlib.sha256(combined).hexdigest(),
        }
    return result


async def snapshot_db_table_hashes(
    conn: asyncpg.Connection,
    schema_name: str = 'public',
) -> dict[str, dict[str, object]]:
    """Compute repeatable-read read-only row counts and deterministic SHA-256 hashes for all schema tables."""
    validated_schema = _validate_schema_name(schema_name)
    if not getattr(conn, 'is_in_transaction', lambda: False)():
        async with conn.transaction(isolation='repeatable_read', readonly=True):
            return await _collect_table_hashes(conn, validated_schema)
    return await _collect_table_hashes(conn, validated_schema)


def verify_backup_manifest(backup_dir: Path | str) -> dict[str, object]:
    """Verify database.dump, media, and catalogue checksums against manifest.json."""
    root = Path(backup_dir).resolve()
    manifest_path = root / 'manifest.json'
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError('CHECKSUM_MISMATCH: missing or invalid manifest.json')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict) or not isinstance(manifest.get('files'), dict):
        raise ValueError('CHECKSUM_MISMATCH: invalid manifest schema')
    files = manifest['files']
    if 'database.dump' not in files:
        raise ValueError('CHECKSUM_MISMATCH: database.dump missing from manifest')
    if manifest.get('dump_sha256') is not None and manifest['dump_sha256'] != files['database.dump']:
        raise ValueError('CHECKSUM_MISMATCH: database.dump digest mismatch in manifest')
    for rel_path, expected_sha in files.items():
        rel = Path(rel_path)
        target = root / rel
        if (
            not isinstance(rel_path, str)
            or rel.is_absolute()
            or '..' in rel.parts
            or target.is_symlink()
            or not target.resolve().is_relative_to(root)
            or not target.is_file()
            or not isinstance(expected_sha, str)
            or _sha256_file(target) != expected_sha
        ):
            raise ValueError(f'CHECKSUM_MISMATCH: {rel_path}')
    return manifest


def _load_require_disposable_dsn():
    try:
        from scripts.disposable_test_db import require_disposable_dsn
        return require_disposable_dsn
    except ImportError:
        root_str = str(_REPO_ROOT)
        if root_str not in sys.path:
            sys.path.insert(0, root_str)
        from scripts.disposable_test_db import require_disposable_dsn
        return require_disposable_dsn


def _normalize_loopback(host: str | None) -> str:
    if host in ('127.0.0.1', 'localhost'):
        return '127.0.0.1'
    return host or ''


def _validate_disposable_source_dsn(source_dsn: str) -> tuple[str, int, str, str, str]:
    if not isinstance(source_dsn, str) or not source_dsn.strip():
        raise ValueError('Disposable PostgreSQL source DSN required')
    src = urlsplit(source_dsn)
    db_name = unquote(src.path.lstrip('/'))
    if (
        src.scheme not in ('postgresql', 'postgres')
        or src.hostname not in ('127.0.0.1', 'localhost', '::1')
        or not db_name
        or 'TEST' not in db_name.upper()
        or src.query
        or src.fragment
    ):
        raise ValueError('Refusing restore drill: source_dsn must target a local TEST database')

    require_disposable_dsn = _load_require_disposable_dsn()
    disposable_raw = require_disposable_dsn(os.environ)
    disp = urlsplit(disposable_raw)

    if (
        _normalize_loopback(src.hostname) != _normalize_loopback(disp.hostname)
        or (src.port or 5432) != (disp.port or 5432)
        or unquote(src.username or '') != unquote(disp.username or '')
        or unquote(src.password or '') != unquote(disp.password or '')
    ):
        raise ValueError('Refusing restore drill: source_dsn does not match validated disposable server')

    return (
        src.hostname,
        src.port or 5432,
        unquote(src.username or ''),
        unquote(src.password or ''),
        db_name,
    )


def _pg_subprocess_env(host: str, port: int, user: str, password: str, database: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith('PG')}
    env.update(
        PGHOST=host,
        PGPORT=str(port),
        PGUSER=user,
        PGPASSWORD=password,
        PGDATABASE=database,
    )
    return env


def _build_dsn(host: str, port: int, user: str, password: str, database: str) -> str:
    from urllib.parse import quote
    formatted_host = f'[{host}]' if ':' in host else host
    return (
        f'postgresql://{quote(user, safe="")}:{quote(password, safe="")}'
        f'@{formatted_host}:{port}/{quote(database, safe="")}'
    )


async def run_synthetic_restore_drill(
    source_dsn: str,
    *,
    work_dir: Path | str,
    media_dir: Path | str | None = None,
    catalogue_path: Path | str | None = None,
    schema: str | None = None,
) -> dict[str, object]:
    """Run an isolated disposable pg_dump/pg_restore + table-hash/media/catalogue verification drill."""
    host, port, user, password, source_db = _validate_disposable_source_dsn(source_dsn)
    target_schema = _validate_schema_name(schema or 'public')

    work_root = Path(work_dir).resolve()
    backup_dir = work_root / 'backup'
    restore_dir = work_root / 'restored'
    backup_dir.mkdir(parents=True, exist_ok=False)
    restore_dir.mkdir(parents=True, exist_ok=False)

    src_conn = await asyncpg.connect(source_dsn, timeout=10)
    try:
        before_hashes = await snapshot_db_table_hashes(src_conn, schema_name=target_schema)
    finally:
        await src_conn.close()

    dump_path = backup_dir / 'database.dump'
    pg_env = _pg_subprocess_env(host, port, user, password, source_db)
    dump_proc = subprocess.run(
        ['pg_dump', '-Fc', '--no-password', f'--schema={target_schema}', '-f', str(dump_path)],
        env=pg_env,
        capture_output=True,
        timeout=300,
    )
    if dump_proc.returncode != 0 or not dump_path.is_file() or dump_path.stat().st_size == 0:
        err = scrub_secrets(dump_proc.stderr.decode('utf-8', errors='replace'))
        raise RuntimeError(f'pg_dump failed: {err}')
    dump_sha256 = _sha256_file(dump_path)

    toc_proc = subprocess.run(
        ['pg_restore', '-l', str(dump_path)],
        env=pg_env,
        capture_output=True,
        timeout=120,
    )
    if toc_proc.returncode != 0:
        err = scrub_secrets(toc_proc.stderr.decode('utf-8', errors='replace'))
        raise RuntimeError(f'pg_restore -l TOC check failed: {err}')
    toc_lines = [
        line for line in toc_proc.stdout.decode('utf-8', errors='replace').splitlines()
        if line.strip() and not line.lstrip().startswith(';')
    ]
    toc_entries = len(toc_lines)

    tracked_files: dict[str, str] = {'database.dump': dump_sha256}
    media_manifest: dict[str, str] = {}
    if media_dir is not None:
        media_root = Path(media_dir).resolve()
        media_manifest = compute_dir_manifest(media_root)
        backup_media_root = backup_dir / 'media'
        backup_media_root.mkdir(parents=True, exist_ok=True)
        for rel_posix, expected_sha in media_manifest.items():
            dest = backup_media_root / rel_posix
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(media_root / rel_posix, dest)
            tracked_files[f'media/{rel_posix}'] = expected_sha

    catalogue_present = False
    if catalogue_path is not None:
        cat_src = Path(catalogue_path)
        if cat_src.is_symlink() or not cat_src.is_file():
            raise ValueError('Invalid catalogue_path: must be a regular non-symlink file')
        cat_resolved = cat_src.resolve()
        backup_cat_dir = backup_dir / 'catalogue'
        backup_cat_dir.mkdir(parents=True, exist_ok=True)
        cat_dest = backup_cat_dir / 'models.json'
        shutil.copyfile(cat_resolved, cat_dest)
        cat_sha = _sha256_file(cat_dest)
        tracked_files['catalogue/models.json'] = cat_sha
        catalogue_present = True

    manifest = {
        'schema': 1,
        'classification': 'synthetic_restore_drill',
        'target_schema': target_schema,
        'dump_file': 'database.dump',
        'dump_sha256': dump_sha256,
        'toc_entries': toc_entries,
        'files': tracked_files,
        'media': {'present': media_dir is not None, 'file_count': len(media_manifest)},
        'catalogue': {'present': catalogue_present, 'path': 'catalogue/models.json'},
    }
    (backup_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    verify_backup_manifest(backup_dir)

    temp_db = f'dw05_drill_{uuid.uuid4().hex[:16]}'
    admin_dsn = _build_dsn(host, port, user, password, 'postgres')
    temp_dsn = _build_dsn(host, port, user, password, temp_db)

    admin_conn = await asyncpg.connect(admin_dsn, timeout=10)
    created = False
    try:
        await admin_conn.execute(f'CREATE DATABASE "{temp_db}" TEMPLATE template0 ENCODING \'UTF8\'')
        created = True

        restore_env = _pg_subprocess_env(host, port, user, password, temp_db)
        restore_proc = subprocess.run(
            [
                'pg_restore',
                '--exit-on-error',
                '--no-password',
                '--no-owner',
                '--no-privileges',
                '-d',
                temp_db,
                str(dump_path),
            ],
            env=restore_env,
            capture_output=True,
            timeout=300,
        )
        if restore_proc.returncode != 0:
            err = scrub_secrets(restore_proc.stderr.decode('utf-8', errors='replace'))
            raise RuntimeError(f'pg_restore failed: {err}')

        restored_conn = await asyncpg.connect(temp_dsn, timeout=10)
        try:
            after_hashes = await snapshot_db_table_hashes(restored_conn, schema_name=target_schema)
        finally:
            await restored_conn.close()

        if not after_hashes:
            raise RuntimeError(f'RESTORE_EMPTY_SCHEMA: no base tables restored in schema {target_schema}')
        if set(before_hashes) != set(after_hashes):
            raise RuntimeError('RESTORE_TABLE_HASH_MISMATCH: restored table set differs from source')
        mismatched = [
            tbl for tbl in before_hashes
            if before_hashes[tbl] != after_hashes[tbl]
        ]
        if mismatched:
            raise RuntimeError(f'RESTORE_TABLE_HASH_MISMATCH: {", ".join(sorted(mismatched))}')

        verified_manifest = verify_backup_manifest(backup_dir)
        if media_dir is not None:
            restored_media_root = restore_dir / 'media'
            restored_media_root.mkdir(parents=True, exist_ok=True)
            for rel_posix, expected_sha in media_manifest.items():
                target = restored_media_root / rel_posix
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(backup_dir / 'media' / rel_posix, target)
                if _sha256_file(target) != expected_sha:
                    raise ValueError(f'CHECKSUM_MISMATCH: restored media/{rel_posix}')

        if catalogue_present:
            restored_cat_dir = restore_dir / 'catalogue'
            restored_cat_dir.mkdir(parents=True, exist_ok=True)
            restored_cat = restored_cat_dir / 'models.json'
            shutil.copyfile(backup_dir / 'catalogue' / 'models.json', restored_cat)
            if _sha256_file(restored_cat) != verified_manifest['files']['catalogue/models.json']:
                raise ValueError('CHECKSUM_MISMATCH: restored catalogue/models.json')
    finally:
        try:
            if created:
                await admin_conn.execute(f'DROP DATABASE IF EXISTS "{temp_db}" WITH (FORCE)')
        finally:
            await admin_conn.close()

    return {
        'ok': True,
        'status': 'SYNTHETIC_RESTORE_DRILL_PASS',
        'classification': 'synthetic_restore_drill',
        'actual_vds_backup_restore_drill': 'NOT_RUN',
        'formal_r125_acceptance': 'PREP_ONLY_0_OF_5',
        'temp_database_dropped': True,
        'schema': target_schema,
        'dump_sha256': dump_sha256,
        'toc_entries': toc_entries,
        'tables_verified': len(after_hashes),
        'media_files_verified': len(media_manifest),
        'catalogue_verified': catalogue_present,
        'backup_dir': str(backup_dir),
        'restore_dir': str(restore_dir),
        'manifest_path': str(backup_dir / 'manifest.json'),
    }

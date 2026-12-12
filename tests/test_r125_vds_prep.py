"""R1-25 Independent Prep tests (DW05-PRE03: PREP_ONLY_0_OF_5).

Pure unit tests + disposable PostgreSQL AT-RECOVERY synthetic restore drill.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from uuid import uuid4

import pytest

from elevenbot import r120_manual_credit as r120
from elevenbot import r121_legal as r121
from elevenbot import r122_support as r122
from elevenbot.r125_vds_prep import (
    compute_backup_budget_bytes,
    compute_dir_manifest,
    compute_stage_budget_bytes,
    detect_forbidden_commands,
    rollback_compatibility_decision,
    run_synthetic_restore_drill,
    scrub_secrets,
    validate_release_shas,
    validate_vds_preflight,
    verify_backup_manifest,
)
from scripts.disposable_test_db import require_disposable_dsn

_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')

_REPO_ROOT = Path(__file__).resolve().parents[1]
_MIB = 1024 * 1024
_GIB = 1024 * 1024 * 1024

_VALID_HEAD_SHA = '9da2663b1293a3620e9b8f7dd781f1ed482d1790'
_VALID_TREE_SHA = 'd6b1b6b3c40f7ee5769e713b4360af0ad65a0d60'

_SECRET_BOT_TOKEN = '123456789:AAH-SUPER-SECRET-BOT-TOKEN-DO-NOT-LEAK'
_SECRET_DB_PASS = 'Sup3rSecretDbPass_R125!'
_SECRET_SESSION = 'session-secret-top-confidential-xyz987'
_SECRET_BEARER = 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.secretpayload.sig'


def _assert_no_secrets(payload: object) -> None:
    serialized = payload if isinstance(payload, str) else json.dumps(payload, default=str, ensure_ascii=False)
    for secret in (_SECRET_BOT_TOKEN, _SECRET_DB_PASS, _SECRET_SESSION, _SECRET_BEARER, 'secretpayload'):
        assert secret not in serialized, f'Secret fragment leaked in output: {secret[:8]}...'


def _base_valid_env() -> dict[str, str]:
    return {
        'TELEGRAM_BOT_TOKEN': _SECRET_BOT_TOKEN,
        'DATABASE_URL': f'postgresql://elevenbot_app:{_SECRET_DB_PASS}@db:5432/elevenbot',
        'DATABASE_MIGRATION_URL': f'postgresql://elevenbot:{_SECRET_DB_PASS}@db:5432/elevenbot',
        'SESSION_SECRET': _SECRET_SESSION,
        'MINIAPP_URL': 'https://app.example.test',
        'ADMIN_MINIAPP_URL': 'https://admin.example.test',
        'AUTH_HEADER': _SECRET_BEARER,
    }


def _run_preflight(**overrides: object) -> dict[str, object]:
    params: dict[str, object] = {
        'source_head': _VALID_HEAD_SHA,
        'source_tree': _VALID_TREE_SHA,
        'env_vars': _base_valid_env(),
        'free_bytes': 6 * _GIB,
        'image_size': 900 * _MIB,
        'db_size': 20 * _MIB,
        'archive_size': 10 * _MIB,
        'port_bindings': ('127.0.0.1:8091',),
        'migrations_dir': _REPO_ROOT / 'migrations',
    }
    params.update(overrides)
    return validate_vds_preflight(**params)


def test_r125_release_sha_validation():
    assert validate_release_shas(_VALID_HEAD_SHA, _VALID_TREE_SHA) == (_VALID_HEAD_SHA, _VALID_TREE_SHA)

    for bad_head, bad_tree in (
        (_VALID_HEAD_SHA.upper(), _VALID_TREE_SHA),
        (_VALID_HEAD_SHA, _VALID_TREE_SHA[:12]),
        (f'{_VALID_HEAD_SHA}-dirty', _VALID_TREE_SHA),
        ('not-a-hex-sha-at-all-00000000000000000000', _VALID_TREE_SHA),
        ('', _VALID_TREE_SHA),
    ):
        with pytest.raises(ValueError, match='INVALID_RELEASE_SHA'):
            validate_release_shas(bad_head, bad_tree)


def test_r125_preflight_fail_closed_and_secret_scrubbing():
    base_env = _base_valid_env()

    # Baseline valid config passes cleanly
    baseline = _run_preflight()
    assert baseline['ok'] is True
    assert baseline['status'] == 'PASS'
    assert baseline['errors'] == []

    # Missing required env vars -> fail-closed
    for required_key in ('TELEGRAM_BOT_TOKEN', 'DATABASE_URL', 'MINIAPP_URL', 'ADMIN_MINIAPP_URL', 'SESSION_SECRET'):
        missing_env = dict(base_env)
        missing_env.pop(required_key)
        res = _run_preflight(env_vars=missing_env)
        assert res['ok'] is False
        assert res['status'] == 'FAIL'
        assert any(err.startswith(f'MISSING_REQUIRED_ENV: {required_key}') for err in res['errors'])
        _assert_no_secrets(res)

    # Non-HTTPS MINIAPP_URL / ADMIN_MINIAPP_URL -> fail-closed
    for key in ('MINIAPP_URL', 'ADMIN_MINIAPP_URL'):
        bad_tls = dict(base_env)
        bad_tls[key] = 'http://insecure.example.test'
        res = _run_preflight(env_vars=bad_tls)
        assert res['ok'] is False
        assert any(err.startswith(f'INVALID_HTTPS_URL: {key}') for err in res['errors'])
        _assert_no_secrets(res)

    # Same origin for user & admin Mini App -> fail-closed
    same_origin = dict(base_env)
    same_origin['ADMIN_MINIAPP_URL'] = 'https://app.example.test/admin'
    same_res = _run_preflight(env_vars=same_origin)
    assert same_res['ok'] is False
    assert any(err.startswith('MINIAPP_ORIGIN_CONFLICT') for err in same_res['errors'])
    _assert_no_secrets(same_res)

    # Public 0.0.0.0:5432 DB port binding -> fail-closed
    public_db_res = _run_preflight(port_bindings=('0.0.0.0:5432',))
    assert public_db_res['ok'] is False
    assert any(err.startswith('NON_LOOPBACK_PORT_BINDING') for err in public_db_res['errors'])
    _assert_no_secrets(public_db_res)

    # Secrets inside error-producing inputs (e.g. DSN/token in URL or command) must never leak
    leaky_env = dict(base_env)
    leaky_env['MINIAPP_URL'] = f'http://user:{_SECRET_DB_PASS}@app.example.test'
    leaky_res = _run_preflight(
        env_vars=leaky_env,
        commands=(f'TELEGRAM_BOT_TOKEN={_SECRET_BOT_TOKEN} SESSION_SECRET={_SECRET_SESSION} docker compose down -v',),
    )
    assert leaky_res['ok'] is False
    _assert_no_secrets(leaky_res)

    raw_log = (
        f'token={_SECRET_BOT_TOKEN} '
        f'dsn=postgresql://elevenbot:{_SECRET_DB_PASS}@127.0.0.1:5432/elevenbot '
        f'SESSION_SECRET={_SECRET_SESSION} Authorization: {_SECRET_BEARER}'
    )
    scrubbed = scrub_secrets(raw_log)
    _assert_no_secrets(scrubbed)


def test_r125_disk_guard_boundary_math():
    img = 1024 * _MIB
    db = 64 * _MIB
    arc = 32 * _MIB
    expected_stage = max(4 * _GIB, 3 * img + 2 * db + 2 * arc + 512 * _MIB)
    expected_backup = 2 * db + 512 * _MIB

    assert compute_stage_budget_bytes(img, db, arc) == expected_stage
    assert compute_backup_budget_bytes(db) == expected_backup

    # Below 4 GiB minimum (small image) -> STAGE_SPACE_INSUFFICIENT
    low_4g = _run_preflight(free_bytes=4 * _GIB - 1, image_size=100 * _MIB, db_size=10 * _MIB, archive_size=5 * _MIB)
    assert low_4g['ok'] is False
    assert any(err.startswith('STAGE_SPACE_INSUFFICIENT') for err in low_4g['errors'])

    # Below 3*img + 2*db + 2*arc + 512MiB -> STAGE_SPACE_INSUFFICIENT
    big_img = 2 * _GIB
    stage_req = compute_stage_budget_bytes(big_img, db, arc)
    assert stage_req > 4 * _GIB
    below_stage = _run_preflight(free_bytes=stage_req - 1, image_size=big_img, db_size=db, archive_size=arc)
    assert below_stage['ok'] is False
    assert any(err.startswith('STAGE_SPACE_INSUFFICIENT') for err in below_stage['errors'])

    # Exact stage threshold passes
    exact_stage = _run_preflight(free_bytes=stage_req, image_size=big_img, db_size=db, archive_size=arc)
    assert exact_stage['ok'] is True
    assert exact_stage['stage_required_bytes'] == stage_req

    # Below 2*db + 512MiB backup threshold -> BACKUP_SPACE_INSUFFICIENT
    big_db = 2 * _GIB
    backup_req = compute_backup_budget_bytes(big_db)
    below_backup = _run_preflight(free_bytes=backup_req - 1, image_size=0, db_size=big_db, archive_size=0)
    assert below_backup['ok'] is False
    assert any(err.startswith('BACKUP_SPACE_INSUFFICIENT') for err in below_backup['errors'])

    # Exact backup threshold (when >= 4 GiB stage threshold too)
    exact_backup = _run_preflight(free_bytes=backup_req, image_size=0, db_size=big_db, archive_size=0)
    assert exact_backup['backup_required_bytes'] == backup_req
    assert not any(err.startswith('BACKUP_SPACE_INSUFFICIENT') for err in exact_backup['errors'])


def test_r125_env_digest_change_requires_recreate():
    digest_a = hashlib.sha256(b'env-v1').hexdigest()
    digest_b = hashlib.sha256(b'env-v2').hexdigest()

    unchanged = _run_preflight(prev_env_digest=digest_a, new_env_digest=digest_a)
    assert unchanged['ok'] is True
    assert unchanged['recreate_required'] is False

    changed = _run_preflight(prev_env_digest=digest_a, new_env_digest=digest_b)
    assert changed['ok'] is True
    assert changed['recreate_required'] is True


def test_r125_forbidden_commands_detection():
    for cmd in (
        'docker compose down -v',
        'docker compose -f compose.yaml down --volumes',
        'docker system prune -a -f',
        'docker volume prune --force',
    ):
        hits = detect_forbidden_commands([cmd])
        assert hits, f'Expected forbidden command detection for: {cmd}'
        assert all(hit.startswith('FORBIDDEN_DESTRUCTIVE_OP:') for hit in hits)

    safe = detect_forbidden_commands(['docker compose up -d --no-deps miniapp'])
    assert safe == []


def test_r125_migration_manifest_order_084_085_086(tmp_path):
    migrations_dir = _REPO_ROOT / 'migrations'
    files = sorted(p.name for p in migrations_dir.glob('*.sql'))
    prefixes = {name.split('_', 1)[0]: name for name in files}
    assert '084' in prefixes
    assert '085' in prefixes
    assert '086' in prefixes
    assert files.index(prefixes['085']) < files.index(prefixes['086'])

    preflight_ok = _run_preflight(migrations_dir=migrations_dir)
    assert preflight_ok['ok'] is True

    # Missing 086 fails MIGRATION_ORDER_INVALID
    bad_dir = tmp_path / 'bad_migrations'
    bad_dir.mkdir()
    (bad_dir / '085_only.sql').write_text('-- stub\n', encoding='utf-8')
    bad_res = _run_preflight(migrations_dir=bad_dir)
    assert bad_res['ok'] is False
    assert any(err.startswith('MIGRATION_ORDER_INVALID') for err in bad_res['errors'])


def test_r125_rollback_compatibility_decision():
    assert (
        rollback_compatibility_decision(schema_changed=True, new_writes_occurred=True)
        == 'STOP_AND_RESTORE_FROM_BACKUP'
    )
    assert (
        rollback_compatibility_decision(schema_changed=False, new_writes_occurred=True)
        == 'COMPATIBLE_IMAGE_ROLLBACK'
    )


@requires_pg
async def test_r125_at_recovery_synthetic_restore_drill(env, tmp_path):
    assert shutil.which('pg_dump'), 'pg_dump binary is required for AT-RECOVERY'
    assert shutil.which('pg_restore'), 'pg_restore binary is required for AT-RECOVERY'

    pool, _cfg, svc, owner = env
    dsn = require_disposable_dsn(os.environ)

    # Seed users, wallets, ledger, promo manual credit receipt (R1-20), legal doc (R1-21), support ticket (R1-22)
    target_user = await svc.identity(101)
    await svc.accept(target_user)

    async with pool.acquire() as conn, conn.transaction():
        schema = await conn.fetchval('SELECT current_schema()')
        await r121.bootstrap(conn)
        prev = await r120.preview_manual_credit(
            conn,
            owner,
            target_user_id=target_user,
            target_telegram_id=101,
            selector_kind='telegram_id',
            selector_value=101,
            mode='demo',
            amount=50,
            unit='darkflow_token',
            reason='R1-25 synthetic AT-RECOVERY fixture credit',
        )
        await r120.confirm_manual_credit(
            conn,
            owner,
            expected_revision=prev['expected_revision'],
            preview_id=prev['preview_id'],
            fingerprint=prev['fingerprint'],
            request_id=uuid4(),
        )
        await r122.create_support_ticket(
            conn,
            target_user,
            request_id=uuid4(),
            text='R1-25 synthetic AT-RECOVERY support ticket',
        )

    media_dir = tmp_path / 'media'
    media_dir.mkdir(parents=True, exist_ok=True)
    media_bytes = b'ID3\x04\x00\x00\x00\x00\x00\x00R125-SYNTHETIC-AUDIO-PAYLOAD'
    media_file = media_dir / 'sample_work.mp3'
    media_file.write_bytes(media_bytes)

    cat_path = tmp_path / 'catalogue.json'
    cat_bytes = json.dumps({'version': 1, 'models': [{'provider': 'clodex', 'model': 'flux-schnell'}]}).encode('utf-8')
    cat_path.write_bytes(cat_bytes)

    pre_media_manifest = compute_dir_manifest(media_dir)
    pre_cat_sha = hashlib.sha256(cat_bytes).hexdigest()

    drill_dir = tmp_path / 'drill'
    result = await run_synthetic_restore_drill(
        dsn,
        work_dir=drill_dir,
        media_dir=media_dir,
        catalogue_path=cat_path,
        schema=schema,
    )

    assert result['ok'] is True
    assert result['status'] == 'SYNTHETIC_RESTORE_DRILL_PASS'
    assert result['classification'] == 'synthetic_restore_drill'
    assert result['actual_vds_backup_restore_drill'] == 'NOT_RUN'
    assert result['formal_r125_acceptance'] == 'PREP_ONLY_0_OF_5'
    assert result['temp_database_dropped'] is True
    assert result['schema'] == schema
    assert result['tables_verified'] >= 150
    assert result['toc_entries'] > 0
    assert result['media_files_verified'] == 1
    assert result['catalogue_verified'] is True

    backup_dir = Path(result['backup_dir'])
    restore_dir = Path(result['restore_dir'])
    manifest = verify_backup_manifest(backup_dir)
    assert manifest['dump_sha256'] == result['dump_sha256']
    assert compute_dir_manifest(restore_dir / 'media') == pre_media_manifest
    assert hashlib.sha256((restore_dir / 'catalogue' / 'models.json').read_bytes()).hexdigest() == pre_cat_sha

    # Mutate one byte in backed-up media file and verify CHECKSUM_MISMATCH
    backup_media = backup_dir / 'media' / 'sample_work.mp3'
    raw = bytearray(backup_media.read_bytes())
    raw[-1] ^= 0xFF
    backup_media.write_bytes(bytes(raw))

    with pytest.raises(ValueError, match='CHECKSUM_MISMATCH'):
        verify_backup_manifest(backup_dir)

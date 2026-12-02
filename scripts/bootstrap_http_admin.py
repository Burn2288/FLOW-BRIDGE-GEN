"""Explicit approved R1 authority import, restricted to disposable PostgreSQL."""
import argparse
import asyncio
import os
import asyncpg
from scripts.disposable_test_db import require_disposable_dsn
from elevenbot.admin_authority import bootstrap_authority


async def bootstrap(external_id, approval, approved_admins=()):
    conn = await asyncpg.connect(require_disposable_dsn(os.environ))
    try:
        return await bootstrap_authority(conn, external_id, approved_admins, approval)
    finally:
        await conn.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approved-telegram-id', type=int, required=True)
    parser.add_argument('--approved-admin-id', type=int, action='append', default=[])
    parser.add_argument('--owner-approval-reference', required=True)
    args = parser.parse_args()
    asyncio.run(bootstrap(args.approved_telegram_id, args.owner_approval_reference, args.approved_admin_id))

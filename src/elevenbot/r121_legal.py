"""R1-21 legal authority (test text, never legal approval).

All functions take an asyncpg Connection. Mutators own an atomic transaction
(nested savepoint when the caller already has a transaction). No files are
written. Missing schema/current pair raises LegalError(503), with no fallback.
bootstrap(conn): migration-owner ONLY, reads package terms.md/privacy.md bytes,
imports missing heads once; never imports identity consent or replaces a head.

Public current(conn, kind) -> LegalDocument; bundle(conn) -> {version: SHA256
of exact pair IDs+hashes, terms: Markdown, privacy: Markdown, documents:
[{kind,version_id,hash}], test_only: True}. LegalDocument includes id, version_id,
kind, revision (head CAS string), version_revision, hash, markdown,
sanitized_html, state (computed draft/published/superseded), effective_at,
created_at, actor_id, reason, source_kind/version, raw_source_hash, rollback_of.

ADMIN save_draft(conn, actor UUID, kind, body={markdown,expected_revision,reason})
-> LegalDocument. preview(..., body={draft_version,expected_revision}) ->
{preview:{id,preview_id,fingerprint,revision,expires_at,valid,warnings}, document,
diff:{before,after}}. Preview durable, actor-bound, 15min, revision-bound;
historical published source accepted for rollback. Publish(..., body=
{expected_revision,preview_id,fingerprint,reason}) -> LegalDocument, ONLY from
current saved draft. rollback(..., body={expected_revision,source_version,
preview_id,fingerprint,reason}) -> new published LegalDocument copied from an
immutable published source. Immediate publication only; unknown fields fail.
delete_draft(..., body={expected_revision,reason}) -> None (pointer tombstone).
versions(conn,kind,cursor=None,limit=20) -> Page<LegalDocument>, revision-desc,
opaque kind-bound cursor, limit1..100. Read history authorization belongs to
the transport; public transport must expose current() only.

accept(conn,user UUID,documents=[{kind,version_id,hash}] exactly pair,
channel='bot'|'user_app',request_id UUID) -> {current,accepted_at,documents,
request_id,replay}; revoke(conn,user,channel,request_id) -> {current:False,
revoked_at,documents:[],request_id,replay}. Acceptance verifies current pair
BEFORE idempotency replay under publication SHARE lock; publish uses UPDATE
lock, same singleton row. User lock serializes accept/revoke. No identity
compatibility projection is changed here. is_current(conn,user) uses explicit
latest acceptance, exact current pair and no later revocation. Old identity
accepted/version1 never proves a hash. legal_consents retains first exact
document evidence; legal_consent_events retains every command and revocation.

export(conn,user_or_none=None) -> deterministic JSON-compatible dictionary,
no generated export time. None exports all legal versions/heads/audit/consent
history for a transport-authorized ADMIN; user UUID exports own evidence and
referenced published versions only. Transport authenticates subject/scope.
Protected operations/segment SQL must use legal_document_heads current pair,
legal_consents exact hashes, latest legal_consent_events.action='accepted'.
CURRENT_SQL is that EXISTS expression, with $1=user UUID (trusted SQL callers
may substitute a fixed column expression); is_current uses the same predicate.

LegalError exposes .status, .code, .message. 422 INVALID_INPUT/UNSAFE_MARKDOWN;
403 ADMIN_REQUIRED; 404 NOT_FOUND; 409 STALE_REVISION/PREVIEW_STALE/
LEGAL_VERSION_STALE/IDEMPOTENCY_CONFLICT/INVALID_STATE; 503
DOCUMENT_NOT_PUBLISHED/LEGAL_SCHEMA_UNAVAILABLE. No423. Authority locks use the
existing ADMIN service, checked afresh even for old previews. Global export
must be authorized by caller. This module never sends messages or creates users.
"""
from datetime import datetime, timezone
import base64
import hashlib
import html
from importlib.resources import files
import json
import re
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from .admin_authority import AuthorityDenied, require_admin

KINDS = ('terms', 'privacy')
MAX_BYTES = 100 * 1024
CURRENT_SQL = """EXISTS (
 SELECT 1 FROM legal_document_heads lt
 JOIN legal_document_versions ltv ON ltv.id=lt.published_id AND ltv.kind='terms' AND ltv.state='published'
 JOIN legal_document_heads lp ON lp.kind='privacy'
 JOIN legal_document_versions lpv ON lpv.id=lp.published_id AND lpv.kind='privacy' AND lpv.state='published'
 JOIN legal_consents lct ON lct.user_id=$1 AND lct.document_version_id=ltv.id AND lct.content_hash=ltv.content_hash
 JOIN legal_consents lcp ON lcp.user_id=$1 AND lcp.document_version_id=lpv.id AND lcp.content_hash=lpv.content_hash
 JOIN legal_consent_events lce ON lce.id=(SELECT latest.id FROM legal_consent_events latest
     WHERE latest.user_id=$1 ORDER BY latest.id DESC LIMIT 1)
 WHERE lt.kind='terms' AND lce.action='accepted'
   AND lce.terms_id=ltv.id AND lce.terms_hash=ltv.content_hash
   AND lce.privacy_id=lpv.id AND lce.privacy_hash=lpv.content_hash
)"""


class LegalError(Exception):
    def __init__(self, status, code, message=None):
        self.status, self.code = status, code
        self.message = message or code
        super().__init__(self.message)


def _fail(status, code):
    raise LegalError(status, code)


def _kind(kind):
    if kind not in KINDS:
        _fail(422, 'INVALID_INPUT')
    return kind


def _uuid(value):
    try:
        return value if isinstance(value, UUID) else UUID(value)
    except (ValueError, TypeError, AttributeError):
        _fail(422, 'INVALID_INPUT')


def _revision(value):
    if isinstance(value, bool) or not re.fullmatch(r'0|[1-9][0-9]{0,18}', str(value)):
        _fail(422, 'INVALID_INPUT')
    value = int(value)
    if value >= 2**63:
        _fail(422, 'INVALID_INPUT')
    return value


def _body(body, fields):
    if not isinstance(body, dict) or set(body) != set(fields):
        _fail(422, 'INVALID_INPUT')
    if 'reason' in body and (not isinstance(body['reason'], str) or not 1 <= len(body['reason'].strip()) <= 200):
        _fail(422, 'INVALID_INPUT')
    return _revision(body['expected_revision'])


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _fingerprint(value):
    return _digest(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


def canonicalize(source):
    """UTF8, LF and no initial BOM; whitespace/trailing newlines are preserved."""
    try:
        raw = source if isinstance(source, bytes) else source.encode('utf-8')
        if not 1 <= len(raw) <= MAX_BYTES:
            _fail(422, 'INVALID_INPUT')
        text = raw.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
        if not text or len(text.encode('utf-8')) > MAX_BYTES or any(ord(c) < 32 and c not in '\n\t' for c in text):
            _fail(422, 'INVALID_INPUT')
    except (UnicodeError, AttributeError):
        _fail(422, 'INVALID_INPUT')
    return text, _digest(text.encode('utf-8')), _digest(raw)


_LINK = re.compile(r'\[([^\]\n]+)\]\(([^\s)]+)\)')


def render(markdown):
    """Small allowlist renderer: paragraphs/headings/lists/https links only."""
    text, _, _ = canonicalize(markdown)
    if '<' in text or '>' in text or '![' in text or re.search(r'(?i)(?:javascript|vbscript|data)\s*:', text):
        _fail(422, 'UNSAFE_MARKDOWN')

    def inline(line):
        out, end = [], 0
        for match in _LINK.finditer(line):
            label, url = match.groups()
            try:
                parsed = urlsplit(url)
                safe = parsed.scheme.lower() == 'https' and parsed.hostname and not parsed.username and not parsed.password
            except ValueError:
                safe = False
            if not safe or any(c in url for c in '\\"\''):
                _fail(422, 'UNSAFE_MARKDOWN')
            out.extend((html.escape(line[end:match.start()]),
                        '<a href="'+html.escape(url, quote=True)+'" rel="noopener noreferrer">'+html.escape(label)+'</a>'))
            end = match.end()
        out.append(html.escape(line[end:]))
        return ''.join(out)

    result, paragraph, listing = [], [], None

    def flush():
        if paragraph:
            result.append('<p>'+'\n'.join(paragraph)+'</p>')
            paragraph.clear()

    for line in text.split('\n'):
        heading = re.fullmatch(r'(#{1,6})\s+(.+)', line)
        item = re.fullmatch(r'\s*(?:([-*+])|[0-9]+[.)])\s+(.+)', line)
        wanted = ('ul' if item[1] else 'ol') if item else None
        if listing and wanted != listing:
            result.append('</'+listing+'>')
            listing = None
        if heading:
            flush()
            level = str(len(heading[1]))
            result.append('<h'+level+'>'+inline(heading[2])+'</h'+level+'>')
        elif item:
            flush()
            if not listing:
                listing = wanted
                result.append('<'+listing+'>')
            result.append('<li>'+inline(item[2])+'</li>')
        elif not line.strip():
            flush()
        else:
            paragraph.append(inline(line))
    flush()
    if listing:
        result.append('</'+listing+'>')
    return '\n'.join(result)


async def _ready(conn):
    if not await conn.fetchval("SELECT to_regclass('legal_publication_state') IS NOT NULL"):
        _fail(503, 'LEGAL_SCHEMA_UNAVAILABLE')


async def _lock(conn, write=False):
    await _ready(conn)
    row = await conn.fetchrow('SELECT * FROM legal_publication_state WHERE id=1 FOR '+('UPDATE' if write else 'SHARE'))
    if row is None:
        _fail(503, 'DOCUMENT_NOT_PUBLISHED')


async def _admin(conn, actor):
    await _ready(conn)
    try:
        await require_admin(conn, _uuid(actor))
    except AuthorityDenied:
        _fail(403, 'ADMIN_REQUIRED')


async def _head(conn, kind, expected=None):
    row = await conn.fetchrow('SELECT * FROM legal_document_heads WHERE kind=$1', _kind(kind))
    if row is None:
        _fail(503, 'DOCUMENT_NOT_PUBLISHED')
    if expected is not None and row['revision'] != expected:
        _fail(409, 'STALE_REVISION')
    return row


def _json_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return value


def _record(row):
    return {key: _json_value(value) for key, value in dict(row).items()}


def _document(row, head):
    result = _record(row)
    result['hash'] = result.pop('content_hash')
    result['version_id'] = result['id']
    result['version_revision'] = str(row['revision'])
    result['revision'] = str(head['revision'])
    result['state'] = ('published' if row['id'] == head['published_id'] else
                       'draft' if row['id'] == head['draft_id'] else 'superseded')
    return result


async def _insert(conn, kind, revision, markdown, content_hash, raw_hash, actor, reason,
                  *, state='draft', source_kind='admin', source_version=None, rollback_of=None):
    return await conn.fetchrow('''INSERT INTO legal_document_versions
        (id,kind,revision,state,markdown,sanitized_html,content_hash,raw_source_hash,
         actor_id,reason,source_kind,source_version,rollback_of,effective_at)
        VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,
               CASE WHEN $4='published' THEN clock_timestamp() ELSE NULL END) RETURNING *''',
        uuid4(),kind,revision,state,markdown,render(markdown),content_hash,raw_hash,
        actor,reason,source_kind,source_version,rollback_of)


async def bootstrap(conn):
    async with conn.transaction():
        await _ready(conn)
        if not await conn.fetchval("SELECT c.relowner=r.oid FROM pg_class c JOIN pg_roles r ON r.rolname=current_user WHERE c.oid='legal_document_heads'::regclass"):
            _fail(403, 'ADMIN_REQUIRED')
        await _lock(conn, True)
        # INSERT is intentionally restricted to the migrator, never a read fallback.
        for kind in KINDS:
            head = await _head(conn, kind)
            if head['published_id'] is not None:
                continue
            source = files('elevenbot').joinpath('legal',kind+'.md').read_bytes()
            markdown, content_hash, raw_hash = canonicalize(source)
            row = await _insert(conn,kind,head['revision']+1,markdown,content_hash,raw_hash,None,
                                'Initial package import; test text only',state='published',
                                source_kind='package_import',source_version='1')
            await conn.execute('UPDATE legal_document_heads SET revision=$2,published_id=$3 WHERE kind=$1',kind,row['revision'],row['id'])
        return await _bundle(conn)


async def _published(conn):
    rows = await conn.fetch('''SELECT v.* FROM legal_document_heads h
        JOIN legal_document_versions v ON v.id=h.published_id AND v.kind=h.kind
        WHERE v.state='published' ORDER BY h.kind''')
    if len(rows) != 2 or {row['kind'] for row in rows} != set(KINDS):
        _fail(503, 'DOCUMENT_NOT_PUBLISHED')
    return {row['kind']: row for row in rows}


def _pair(rows):
    return [{'kind':kind,'version_id':str(rows[kind]['id']),'hash':rows[kind]['content_hash']} for kind in KINDS]


async def _bundle(conn):
    rows = await _published(conn)
    documents = _pair(rows)
    return {'version':_fingerprint(documents),'terms':rows['terms']['markdown'],
            'privacy':rows['privacy']['markdown'],'documents':documents,'test_only':True}


async def bundle(conn):
    async with conn.transaction():
        await _lock(conn)
        return await _bundle(conn)


async def current(conn, kind):
    async with conn.transaction():
        await _lock(conn)
        head = await _head(conn,kind)
        if head['published_id'] is None:
            _fail(503, 'DOCUMENT_NOT_PUBLISHED')
        row = await conn.fetchrow("SELECT * FROM legal_document_versions WHERE id=$1 AND state='published'",head['published_id'])
        if row is None:
            _fail(503, 'DOCUMENT_NOT_PUBLISHED')
        return _document(row,head)


async def _audit(conn, action, actor, kind, row_id, previous_id, reason):
    await conn.execute('''INSERT INTO legal_audit(action,actor_id,kind,version_id,previous_id,reason)
        VALUES($1,$2,$3,$4,$5,$6)''',action,_uuid(actor),kind,row_id,previous_id,reason.strip())


async def save_draft(conn, actor, kind, body):
    expected = _body(body,('markdown','expected_revision','reason'))
    if not isinstance(body['markdown'],str):
        _fail(422, 'INVALID_INPUT')
    markdown, content_hash, raw_hash = canonicalize(body['markdown'])
    async with conn.transaction():
        await _admin(conn,actor)
        await _lock(conn,True)
        head = await _head(conn,kind,expected)
        row = await _insert(conn,kind,expected+1,markdown,content_hash,raw_hash,_uuid(actor),body['reason'].strip())
        await conn.execute('UPDATE legal_document_heads SET revision=$2,draft_id=$3 WHERE kind=$1',kind,row['revision'],row['id'])
        await _audit(conn,'legal.draft_saved',actor,kind,row['id'],head['draft_id'],body['reason'])
        return _document(row,await _head(conn,kind))


async def preview(conn, actor, kind, body):
    expected = _body(body,('draft_version','expected_revision'))
    async with conn.transaction():
        await _admin(conn,actor)
        await _lock(conn)
        head = await _head(conn,kind,expected)
        row = await conn.fetchrow('SELECT * FROM legal_document_versions WHERE id=$1 AND kind=$2',_uuid(body['draft_version']),kind)
        if row is None:
            _fail(404, 'NOT_FOUND')
        if row['state']=='draft' and row['id'] != head['draft_id']:
            _fail(409, 'PREVIEW_STALE')
        id = uuid4()
        fingerprint = _fingerprint({'preview_id':str(id),'version_id':str(row['id']),
            'hash':row['content_hash'],'revision':str(expected),'kind':kind,
            'published_id':str(head['published_id']),'actor':str(_uuid(actor))})
        p = await conn.fetchrow('''INSERT INTO legal_previews
            (id,kind,document_version_id,published_version_id,expected_revision,actor_id,fingerprint,expires_at)
            VALUES($1,$2,$3,$4,$5,$6,$7,clock_timestamp()+interval '15 minutes') RETURNING *''',
            id,kind,row['id'],head['published_id'],expected,_uuid(actor),fingerprint)
        before = await conn.fetchval('SELECT markdown FROM legal_document_versions WHERE id=$1',head['published_id'])
        return {'preview':{'id':str(id),'preview_id':str(id),'fingerprint':fingerprint,'revision':str(expected),
                           'expires_at':_json_value(p['expires_at']),'valid':True,'warnings':['Test text; publication is not legal approval']},
                'document':_document(row,head),'diff':{'before':before,'after':row['markdown']}}


async def _publish(conn, actor, kind, body, rollback=False):
    fields = ('expected_revision','preview_id','fingerprint','reason')+(('source_version',) if rollback else ())
    expected = _body(body,fields)
    async with conn.transaction():
        await _admin(conn,actor)
        await _lock(conn,True)
        head = await _head(conn,kind,expected)
        p = await conn.fetchrow('SELECT * FROM legal_previews WHERE id=$1',_uuid(body['preview_id']))
        if (p is None or p['kind']!=kind or p['actor_id']!=_uuid(actor) or p['expected_revision']!=expected
                or p['fingerprint']!=body['fingerprint'] or p['published_version_id']!=head['published_id']
                or p['expires_at']<=await conn.fetchval('SELECT clock_timestamp()')):
            _fail(409, 'PREVIEW_STALE')
        source = await conn.fetchrow('SELECT * FROM legal_document_versions WHERE id=$1',p['document_version_id'])
        if rollback:
            if source['id']!=_uuid(body['source_version']) or source['state']!='published':
                _fail(409, 'INVALID_STATE')
        elif source['id']!=head['draft_id'] or source['state']!='draft':
            _fail(409, 'PREVIEW_STALE')
        row = await _insert(conn,kind,expected+1,source['markdown'],source['content_hash'],source['raw_source_hash'],
                            _uuid(actor),body['reason'].strip(),state='published',
                            source_version=str(source['id']),rollback_of=source['id'] if rollback else None)
        await conn.execute('UPDATE legal_document_heads SET revision=$2,published_id=$3,draft_id=NULL WHERE kind=$1',kind,row['revision'],row['id'])
        await conn.execute('UPDATE legal_publication_state SET revision=revision+1 WHERE id=1')
        await _audit(conn,'legal.rollback' if rollback else 'legal.published',actor,kind,row['id'],head['published_id'],body['reason'])
        return _document(row,await _head(conn,kind))


async def publish(conn, actor, kind, body):
    return await _publish(conn,actor,kind,body)


async def rollback(conn, actor, kind, body):
    return await _publish(conn,actor,kind,body,True)


async def delete_draft(conn, actor, kind, body):
    expected = _body(body,('expected_revision','reason'))
    async with conn.transaction():
        await _admin(conn,actor)
        await _lock(conn,True)
        head = await _head(conn,kind,expected)
        if head['draft_id'] is None:
            _fail(409, 'INVALID_STATE')
        await conn.execute('UPDATE legal_document_heads SET revision=revision+1,draft_id=NULL WHERE kind=$1',kind)
        await _audit(conn,'legal.draft_deleted',actor,kind,head['draft_id'],None,body['reason'])


def _cursor(kind, revision):
    return base64.urlsafe_b64encode(f'{kind}:{revision}'.encode()).decode().rstrip('=')


async def versions(conn, kind, cursor=None, limit=20):
    _kind(kind)
    if type(limit) is not int or not 1 <= limit <= 100:
        _fail(422, 'INVALID_INPUT')
    before = 2**63-1
    if cursor is not None:
        try:
            cursor_kind, revision = base64.b64decode(cursor+'='*(-len(cursor)%4),altchars=b'-_',validate=True).decode().split(':')
            before = _revision(revision)
            if cursor_kind!=kind or cursor!=_cursor(kind,before):
                _fail(422, 'INVALID_INPUT')
        except (ValueError, TypeError, UnicodeError):
            _fail(422, 'INVALID_INPUT')
    async with conn.transaction():
        await _lock(conn)
        head = await _head(conn,kind)
        rows = await conn.fetch('SELECT * FROM legal_document_versions WHERE kind=$1 AND revision<$2 ORDER BY revision DESC LIMIT $3',kind,before,limit+1)
        return {'items':[_document(row,head) for row in rows[:limit]],
                'next_cursor':_cursor(kind,rows[limit-1]['revision']) if len(rows)>limit else None,
                'as_of':_json_value(await conn.fetchval('SELECT clock_timestamp()'))}


async def _user_lock(conn, user):
    if not await conn.fetchval('SELECT id FROM users WHERE id=$1 FOR UPDATE',_uuid(user)):
        _fail(404, 'NOT_FOUND')


async def _latest(conn, user):
    return await conn.fetchrow('SELECT * FROM legal_consent_events WHERE user_id=$1 ORDER BY id DESC LIMIT 1',_uuid(user))


def _matches(event, rows):
    return bool(event and event['action']=='accepted' and all(
        event[kind+'_id']==rows[kind]['id'] and event[kind+'_hash']==rows[kind]['content_hash'] for kind in KINDS))


async def is_current(conn, user):
    async with conn.transaction():
        await _lock(conn)
        await _published(conn)  # Absent authority is unavailable, never legacy fallback.
        return bool(await conn.fetchval('SELECT '+CURRENT_SQL,_uuid(user)))


def _documents(documents):
    if not isinstance(documents,list) or len(documents)!=2:
        _fail(422, 'INVALID_INPUT')
    result = {}
    for document in documents:
        if not isinstance(document,dict) or set(document)!= {'kind','version_id','hash'}:
            _fail(422, 'INVALID_INPUT')
        kind = _kind(document['kind'])
        if kind in result or not isinstance(document['hash'],str) or not re.fullmatch('[a-f0-9]{64}',document['hash']):
            _fail(422, 'INVALID_INPUT')
        result[kind] = {'kind':kind,'version_id':str(_uuid(document['version_id'])),'hash':document['hash']}
    return [result[kind] for kind in KINDS]


def _channel(channel):
    if channel not in ('bot','user_app'):
        _fail(422, 'INVALID_INPUT')


def _receipt(event, current, replay):
    accepted = event['action']=='accepted'
    return {'current':current,'accepted_at' if accepted else 'revoked_at':_json_value(event['recorded_at']),
            'documents':[{'kind':kind,'version_id':str(event[kind+'_id']),'hash':event[kind+'_hash']} for kind in KINDS] if accepted else [],
            'request_id':str(event['request_id']),'replay':replay}


async def accept(conn, user, documents, channel, request_id):
    documents = _documents(documents)
    _channel(channel)
    user, request_id = _uuid(user), _uuid(request_id)
    async with conn.transaction():
        await _lock(conn)
        rows = await _published(conn)
        if documents!=_pair(rows):
            _fail(409, 'LEGAL_VERSION_STALE')
        await _user_lock(conn,user)
        previous = await conn.fetchrow('SELECT * FROM legal_consent_events WHERE user_id=$1 AND request_id=$2',user,request_id)
        if previous:
            if previous['channel']!=channel or not _matches(previous,rows):
                _fail(409, 'IDEMPOTENCY_CONFLICT')
            return _receipt(previous,_matches(await _latest(conn,user),rows),True)
        now = await conn.fetchval('SELECT clock_timestamp()')
        for kind in KINDS:
            row = rows[kind]
            await conn.execute('''INSERT INTO legal_consents(user_id,document_version_id,content_hash,accepted_at,channel,request_id)
                VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT(user_id,document_version_id) DO NOTHING''',
                user,row['id'],row['content_hash'],now,channel,request_id)
        event = await conn.fetchrow('''INSERT INTO legal_consent_events
            (user_id,action,terms_id,terms_hash,privacy_id,privacy_hash,channel,request_id,recorded_at)
            VALUES($1,'accepted',$2,$3,$4,$5,$6,$7,$8) RETURNING *''',user,
            rows['terms']['id'],rows['terms']['content_hash'],rows['privacy']['id'],rows['privacy']['content_hash'],channel,request_id,now)
        return _receipt(event,True,False)


async def revoke(conn, user, channel, request_id):
    _channel(channel)
    user, request_id = _uuid(user), _uuid(request_id)
    async with conn.transaction():
        await _lock(conn)
        await _user_lock(conn,user)
        previous = await conn.fetchrow('SELECT * FROM legal_consent_events WHERE user_id=$1 AND request_id=$2',user,request_id)
        if previous:
            if previous['action']!='revoked' or previous['channel']!=channel:
                _fail(409, 'IDEMPOTENCY_CONFLICT')
            return _receipt(previous,False,True)
        event = await conn.fetchrow('''INSERT INTO legal_consent_events(user_id,action,channel,request_id)
            VALUES($1,'revoked',$2,$3) RETURNING *''',user,channel,request_id)
        return _receipt(event,False,False)


async def export(conn, user_or_none=None):
    async with conn.transaction(isolation=None if conn.is_in_transaction() else 'repeatable_read'):
        await _lock(conn)
        result = {'format':'r121-legal-v1','test_only':True}
        if user_or_none is None:
            for name, order in (('legal_document_versions','kind,revision'),('legal_document_heads','kind'),
                                ('legal_audit','id'),('legal_consents','user_id,document_version_id'),
                                ('legal_consent_events','id')):
                result[name] = [_record(row) for row in await conn.fetch(f'SELECT * FROM {name} ORDER BY {order}')]
        else:
            user = _uuid(user_or_none)
            result['legal_consents'] = [_record(row) for row in await conn.fetch('SELECT * FROM legal_consents WHERE user_id=$1 ORDER BY document_version_id',user)]
            result['legal_consent_events'] = [_record(row) for row in await conn.fetch('SELECT * FROM legal_consent_events WHERE user_id=$1 ORDER BY id',user)]
            result['legal_document_versions'] = [_record(row) for row in await conn.fetch('''SELECT v.* FROM legal_document_versions v
                WHERE v.id IN (SELECT document_version_id FROM legal_consents WHERE user_id=$1) ORDER BY kind,revision''',user)]
        return result

"""R1-06: concrete owned projection of existing work and settlement records."""
import base64
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import hmac
import json
from urllib.parse import quote
from uuid import UUID

import regex

from .core import Rejected

KINDS = ('image', 'video', 'audio', 'music')
UNIT = 'токенов DarkFlow | Gen'
OPERATIONS = {'image':'images.generate', 'video':'video', 'audio':'audio.speech', 'music':'audio.generate'}


class LibraryError(Rejected):
    def __init__(self, message, status=404):
        super().__init__(message)
        self.status = status


def grapheme_excerpt(prompt, limit=32):
    clusters = regex.findall(r'\X', prompt or '')
    # Keep one readable button line without splitting extended graphemes.
    text = ''.join(clusters[:limit]).replace('\n', ' ').replace('\r', ' ')
    return text + ('…' if len(clusters) > limit else '')


def price_label(price):
    amount, funding = price.get('amount'), price.get('funding')
    if amount is None:
        return 'Грант · Цена неизвестна' if funding == 'grant' else 'Цена неизвестна'
    if funding == 'free':
        return 'Бесплатно'
    value = f"{amount} {price.get('unit') or UNIT}"
    if funding == 'grant':
        return 'Грант · ' + value
    if funding == 'mixed':
        return value + ' · смешанное финансирование'
    if funding == 'unknown':
        return value + ' · источник финансирования неизвестен'
    return value


def work_label(work):
    return (work.get('excerpt') or grapheme_excerpt(work.get('prompt')) or 'Без промпта') + ' | ' + price_label(work['price'])


def _json(value):
    return json.loads(value) if isinstance(value, str) else value or {}


def _select(kind):
    # Only this fixed registry supplies SQL source identifiers.
    state = lambda body, expiry: f"CASE WHEN {expiry}<=now() THEN 'expired' WHEN {body} IS NULL THEN 'missing' ELSE 'available' END"
    if kind == 'image':
        return f"""SELECT w.id::text id,'image' namespace,w.created_at,'succeeded'::text status,
          w.prompt,w.model_id,COALESCE(q.provider,'unknown') provider,'images.generate'::text operation,
          q.request,q.id quote_id,NULL::uuid legacy_job,{state('w.image','w.expires_at')} media_state,w.filename
          FROM image_works w LEFT JOIN task_price_quotes q ON q.update_id=w.update_id
            AND q.user_id=w.user_id AND q.operation='images.generate' AND q.state='accepted'
          WHERE w.user_id=$1
          UNION ALL
          SELECT 'image-job:'||j.update_id::text,'image-job',a.created_at,
          CASE j.status WHEN 'pending' THEN 'queued' WHEN 'submitting' THEN 'dispatching' ELSE j.status END,
          j.prompt,j.model_id,'anymodel','images.generate',q.request,q.id,NULL::uuid,'missing','result.png'
          FROM anymodel_image_jobs j JOIN interaction_attempts a ON a.update_id=j.update_id AND a.user_id=j.user_id
          LEFT JOIN task_price_quotes q ON q.update_id=j.update_id AND q.user_id=j.user_id AND q.state='accepted'
          WHERE j.user_id=$1 AND NOT EXISTS(SELECT 1 FROM image_works w WHERE w.user_id=j.user_id AND w.update_id=j.update_id)"""
    if kind == 'video':
        return f"""SELECT w.id::text id,'video' namespace,w.created_at,w.status,w.prompt,w.model_id,
          w.provider,'video'::text operation,q.request,q.id quote_id,NULL::uuid legacy_job,
          {state('w.video','w.expires_at')} media_state,'video.mp4'::text filename
          FROM video_jobs w LEFT JOIN task_price_quotes q ON q.id=w.id AND q.user_id=w.user_id
            AND q.provider=w.provider AND q.model_id=w.model_id AND q.operation='video' AND q.state='accepted'
          WHERE w.user_id=$1 AND w.status<>'quoted'"""
    if kind == 'audio':
        return f"""SELECT w.id::text id,'speech' namespace,w.created_at,'succeeded'::text status,
          w.input prompt,w.model_id,w.provider,'audio.speech'::text operation,q.request,q.id quote_id,
          NULL::uuid legacy_job,{state('w.audio','w.expires_at')} media_state,'speech.mp3'::text filename
          FROM task_speech_works w LEFT JOIN task_price_quotes q ON q.id=w.id AND q.user_id=w.user_id
            AND q.provider=w.provider AND q.model_id=w.model_id AND q.operation='audio.speech' AND q.state='accepted'
          WHERE w.user_id=$1
          UNION ALL
          SELECT j.id::text,'legacy_audio',j.created_at,j.status,old.text_content,COALESCE(j.model_id,'legacy-speech'),
          'legacy','audio.speech',jsonb_build_object('prompt',old.text_content,'params',jsonb_build_object('voice',old.voice,'speed',old.speed)),
          NULL::uuid,j.id,CASE WHEN f.expires_at<=now() OR f.deleted_at IS NOT NULL THEN 'expired'
            WHEN f.storage_key IS NULL THEN 'missing' ELSE 'available' END,'ozvuchka.mp3'
          FROM jobs j JOIN quotes old ON old.id=j.quote_id LEFT JOIN files f ON f.job_id=j.id WHERE j.user_id=$1"""
    if kind == 'music':
        return f"""SELECT w.id::text id,'music:'||w.provider namespace,w.created_at,
          CASE WHEN w.status IN ('ready','delivering','delivered','delivery_unknown') THEN 'succeeded' ELSE w.status END status,
          COALESCE(q.request->>'prompt','') prompt,q.model_id,w.provider,'audio.generate'::text operation,
          q.request,q.id quote_id,NULL::uuid legacy_job,{state('w.mp3','w.expires_at')} media_state,'music.mp3'::text filename
          FROM clodex_music_jobs w JOIN task_price_quotes q ON q.id=w.id AND q.user_id=w.user_id WHERE w.user_id=$1"""
    raise LibraryError('Неизвестный тип работ.', 422)


async def _price(conn, user, row):
    unknown = {'amount':None, 'unit':None, 'funding':'unknown', 'source':'legacy_unknown'}
    quote_id, job = row['quote_id'], row['legacy_job']
    if quote_id is None and job is None:
        return unknown
    captures = await conn.fetch("""SELECT id,-dr amount FROM ledger WHERE user_id=$1
      AND (($2::uuid IS NOT NULL AND task_quote_id=$2 AND kind='task_capture')
        OR ($3::uuid IS NOT NULL AND job_id=$3 AND kind='capture'))""", user, quote_id, job)
    accounting = await conn.fetchrow('SELECT user_debit,user_refund FROM task_price_accounting WHERE quote_id=$1', quote_id) if quote_id else None
    source, funding = 'ledger', 'unknown'
    if accounting:
        amount = Decimal(accounting['user_debit']) - Decimal(accounting['user_refund'])
        source = 'quote'
    elif captures:
        amount = sum(r['amount'] for r in captures)
    else:
        music = await conn.fetchval("""SELECT -dr FROM clodex_music_ledger
          WHERE user_id=$1 AND quote_id=$2 AND provider=$3 AND kind='capture'""", user, quote_id, row['provider']) if quote_id and row['namespace'].startswith('music:') else None
        if music is None:
            return unknown
        amount, funding = music, 'grant'
    if amount < 0 or amount != int(amount):
        return unknown
    if amount == 0:
        funding = 'free'
    elif funding != 'grant':
        origins = await conn.fetch("""SELECT DISTINCT lot.origin FROM ledger reserve
          JOIN wallet_funding_allocations a ON a.debit_ledger_id=reserve.id
          JOIN wallet_funding_lots lot ON lot.id=a.lot_id
          WHERE reserve.user_id=$1 AND ((reserve.task_quote_id=$2 AND reserve.kind='task_reserve')
            OR (reserve.job_id=$3 AND reserve.kind='reserve'))""", user, quote_id, job)
        kinds = {'paid' if r['origin']=='PAID' else 'grant' if r['origin'] in ('PROMOTIONAL','REFERRAL') else 'unknown' for r in origins}
        funding = next(iter(kinds)) if len(kinds)==1 else 'mixed' if kinds and 'unknown' not in kinds else 'unknown'
    return {'amount':str(int(amount)), 'unit':UNIT, 'funding':funding, 'source':source}


async def _dto(conn, user, kind, row):
    req = _json(row['request'])
    inputs = deepcopy(req.get('params') or {})
    # Credentials are never repeat inputs or presentation metadata.
    for key in list(inputs):
        if any(secret in key.lower() for secret in ('secret','api_key','token','password')):
            del inputs[key]
    inputs['prompt'] = row['prompt'] or ''
    provider, model = row['provider'], row['model_id']
    binding = f"{provider}:{model}:{row['operation']}"
    media = row['media_state']
    if row['status'] != 'succeeded':
        media = 'missing'
    return {'id':row['id'], 'kind':kind, 'demo':(provider=='demo'), 'prompt':row['prompt'] or '', 'excerpt':grapheme_excerpt(row['prompt']),
      'created_at':row['created_at'].isoformat(), 'model':{'binding_id':binding,'provider':provider,'model_id':model,
      'operation':row['operation'],'title':req.get('title') or model}, 'status':row['status'], 'inputs':inputs,
      'price':await _price(conn,user,row), 'media':{'state':media,'download_path':f"/api/v1/works/{kind}/{quote(row['id'],safe='')}" if media=='available' else None}}


def _cursor_key(service):
    # Reuse the existing server secret; this is a read cursor, not a login token.
    return str(service.cfg.token).encode()


def _encode(service, payload):
    data = json.dumps(payload, separators=(',',':'),sort_keys=True).encode()
    return base64.urlsafe_b64encode(data).decode().rstrip('=') + '.' + hmac.new(_cursor_key(service),data,hashlib.sha256).hexdigest()


def _decode(service, cursor, user, kind):
    try:
        if not isinstance(cursor,str) or len(cursor)>2048:
            raise ValueError()
        body, mac = cursor.split('.')
        raw = base64.urlsafe_b64decode(body+'='*(-len(body)%4))
        if not hmac.compare_digest(mac,hmac.new(_cursor_key(service),raw,hashlib.sha256).hexdigest()):
            raise ValueError()
        data = json.loads(raw)
        if set(data)!= {'u','k','at','last'} or data['u']!=str(user) or data['k']!=kind:
            raise ValueError()
        at = datetime.fromisoformat(data['at'])
        last = data['last']
        if at.tzinfo is None or not isinstance(last,list) or len(last)!=3 or not all(isinstance(x,str) for x in last):
            raise ValueError()
        stamp = datetime.fromisoformat(last[0])
        if stamp.tzinfo is None:
            raise ValueError()
        return at, stamp, last[1], last[2]
    except (ValueError,TypeError,KeyError,UnicodeError):
        raise LibraryError('Некорректная страница. Откройте категорию заново.',422) from None


async def library_page(service, user, kind, cursor=None, limit=5):
    source = _select(kind)
    if type(limit) is not int or not 1<=limit<=5:
        raise LibraryError('На странице допускается от1 до5 работ.',422)
    at, stamp, ident, namespace = _decode(service,cursor,user,kind) if cursor is not None else (datetime.now(timezone.utc),None,None,None)
    async with service.pool.acquire() as conn:
        await service.authorize(conn,user)
        rows = await conn.fetch(f"""SELECT * FROM ({source}) works WHERE created_at<=$2
          AND ($3::timestamptz IS NULL OR (created_at,id,namespace)<($3,$4::text,$5::text))
          ORDER BY created_at DESC,id DESC,namespace DESC LIMIT $6""",user,at,stamp,ident,namespace,limit+1)
        items = [await _dto(conn,user,kind,row) for row in rows[:limit]]
    next_cursor = None
    if len(rows)>limit:
        last=rows[limit-1]
        next_cursor=_encode(service,{'u':str(user),'k':kind,'at':at.isoformat(),'last':[last['created_at'].isoformat(),last['id'],last['namespace']]})
    return {'items':items,'next_cursor':next_cursor,'as_of':at.isoformat()}


async def _read(service,user,kind,ident):
    source = _select(kind)
    if not isinstance(ident,str) or not 1<=len(ident)<=100:
        raise LibraryError('Работа не найдена.')
    async with service.pool.acquire() as conn:
        await service.authorize(conn,user)
        rows=await conn.fetch(f'SELECT * FROM ({source}) works WHERE id=$2',user,ident)
        if len(rows)!=1:
            raise LibraryError('Работа не найдена.')
        row=rows[0]
        return row,await _dto(conn,user,kind,row)


async def library_work(service,user,kind,ident):
    return (await _read(service,user,kind,ident))[1]


async def library_repeat(service,user,kind,ident):
    _,work=await _read(service,user,kind,ident)
    warnings=[]
    if not work['prompt']:
        warnings.append('Исторический промпт не сохранился. Введите его заново.')
    if work['model']['provider'] in ('unknown','legacy'):
        warnings.append('Историческая модель может быть недоступна. Новый расчёт проверит текущие возможности.')
    return {'draft':{'binding_id':work['model']['binding_id'],'category':kind,'inputs':deepcopy(work['inputs']),
                     'upload_ids':[],'mode':'live'},'warnings':warnings}


async def library_media(service,user,kind,ident):
    row,work=await _read(service,user,kind,ident)
    if work['media']['state']!='available':
        raise LibraryError('Файл недоступен или срок хранения истёк.',410 if work['media']['state']=='expired' else 404)
    try:
        if kind in ('image','video','audio'):
            value=await getattr(service,kind+'_work')(user,ident)
            data,filename=value[kind],value['filename']
        else:
            async with service.pool.acquire() as conn:
                await service.authorize(conn,user)
                data=await conn.fetchval("""SELECT mp3 FROM clodex_music_jobs WHERE id=$1 AND user_id=$2
                  AND provider=$3 AND expires_at>now() AND status IN ('ready','delivering','delivered','delivery_unknown')""",UUID(ident),user,row['provider'])
            filename='demo-music.mp3' if row['provider']=='demo' else 'music.mp3'
        if not isinstance(data,bytes):
            raise LibraryError('Файл недоступен.',410)
        return {'data':data,'filename':filename,'demo':(row['provider']=='demo')}
    except Rejected as error:
        # A missing/corrupt legacy file keeps the established non-disclosing404.
        # Known expiry is distinguished above, before resolving stored bytes.
        raise LibraryError(str(error),404) from None


def media_type(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data.startswith((b'GIF87a',b'GIF89a')):
        return 'image/gif'
    if data[4:8]==b'ftyp':
        return 'video/mp4'
    if data.startswith(b'RIFF') and data[8:12]==b'WAVE':
        return 'audio/wav'
    if data.startswith(b'ID3') or (len(data)>1 and data[0]==255 and data[1]&224==224):
        return 'audio/mpeg'
    return 'application/octet-stream'

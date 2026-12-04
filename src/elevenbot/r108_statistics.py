"""Finite read-only R1-08 dashboard; UTC instants and half-open periods.

Unknown pre-instrumentation activity is never converted to zero. Current stock
metrics are snapshots, not reconstructed historical populations.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from .consent import CURRENT_VERSION
from .r108_finance import read_statistics_finance

UTC = timezone.utc
PERIODS = {'24h': timedelta(hours=24), '7d': timedelta(days=7), '30d': timedelta(days=30)}
ROW_LIMIT = 200000


def window(query, now, beginning):
    if set(query) - {'period', 'timezone', 'from', 'to', 'currency'}:
        raise ValueError('Unsupported statistics filter')
    if any(len(query.getall(k)) != 1 for k in query) if hasattr(query, 'getall') else False:
        raise ValueError('Duplicate statistics filter')
    zone_name=query.get('timezone','UTC')
    zone = UTC if zone_name=='UTC' else ZoneInfo(zone_name)
    period = query.get('period', '7d')
    if period not in (*PERIODS, 'all'):
        raise ValueError('Invalid period')
    if period == 'all' and ('from' in query or 'to' in query):
        raise ValueError('All-time is a current snapshot')
    if ('from' in query) != ('to' in query):
        raise ValueError('Both boundaries are required')
    end = datetime.fromisoformat(query['to']) if 'to' in query else now
    start = datetime.fromisoformat(query['from']) if 'from' in query else beginning if period == 'all' else end - PERIODS[period]
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError('Aware boundaries required')
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    if end <= start or end > now or ('from' in query and end-start > timedelta(days=366)):
        raise ValueError('Invalid statistics interval')
    return period, start, end, zone


def metric(name, value, previous=None, *, observed=None, complete=True, unit='users'):
    delta = None if previous in (None, 0) or value is None else str(((Decimal(value)-Decimal(previous))*100/Decimal(previous)).quantize(Decimal('.01')))
    return {'metric': name, 'value': None if value is None else str(value),
            'previous': None if previous is None else str(previous), 'delta_percent': delta,
            'observed': None if observed is None else str(observed), 'coverage_complete': complete, 'unit': unit}


async def activity(conn, start, end):
    # A finite source budget fails closed; LIMIT never becomes a silently partial total.
    rows = await conn.fetch('''SELECT user_id,channel,occurred_at FROM meaningful_events
      WHERE occurred_at >= $1 AND occurred_at < $2 ORDER BY occurred_at LIMIT 200001''', start, end)
    if len(rows) > ROW_LIMIT:
        raise OverflowError('Activity source budget exceeded')
    return rows


def counts(rows):
    return {'active_users': len({r['user_id'] for r in rows}),
            'active_bot': len({r['user_id'] for r in rows if r['channel']=='bot'}),
            'active_app': len({r['user_id'] for r in rows if r['channel']=='app'}),
            'event_count': len(rows)}


async def job_breakdown(conn,start,end):
    # Existing operational facts. A quote alone is not a dispatched generation.
    rows=await conn.fetch("""
      WITH facts AS (
        SELECT q.provider,q.model_id,q.operation AS category,d.state AS status,'unknown'::text AS mode
        FROM task_dispatch d JOIN task_price_quotes q ON q.id=d.quote_id
        WHERE q.state='accepted' AND q.accepted_at >= $1 AND q.accepted_at < $2
        UNION ALL
        SELECT 'unknown',coalesce(model_id,'unknown'),'speech',status,mode
        FROM jobs WHERE created_at >= $1 AND created_at < $2
      ) SELECT provider,model_id,category,status,mode,count(*)::text AS count
      FROM facts GROUP BY provider,model_id,category,status,mode
      ORDER BY provider,model_id,category,status,mode LIMIT 201
    """,start,end)
    if len(rows)>200:
        return {'groups':[],'unavailable':True,'note':'Превышен предел 200 групп; частичные итоги не показаны.'}
    return {'groups':[dict(r) for r in rows],'unavailable':False,
      'note':'Сохранённые dispatch/legacy jobs; текущий статус, не история переходов. Provider reachability — н/д: внешняя проверка не выполняется.'}


async def read_statistics(conn, query):
    now = await conn.fetchval('SELECT transaction_timestamp()')
    coverage = await conn.fetchval('SELECT started_at FROM r108_activity_coverage WHERE id=1')
    if coverage is None:
        raise RuntimeError('Activity coverage unavailable')
    beginning = await conn.fetchval('SELECT coalesce(min(created_at),$1) FROM users', coverage)
    period, start, end, zone = window(query, now, min(beginning, coverage))
    current = await conn.fetchrow('''SELECT count(*) AS audience,
      count(*) FILTER(WHERE EXISTS(SELECT 1 FROM identities i WHERE i.user_id=u.id
         AND i.terms_version=$1 AND i.accepted_at IS NOT NULL)) AS consent
      FROM users u WHERE EXISTS(SELECT 1 FROM identities i WHERE i.user_id=u.id)''', CURRENT_VERSION)
    new = await conn.fetchval('SELECT count(*) FROM users WHERE created_at >= $1 AND created_at < $2', start, end)
    old_start = start-(end-start)
    prev_new = None if period=='all' else await conn.fetchval('SELECT count(*) FROM users WHERE created_at >= $1 AND created_at < $2', old_start, start)
    values = [metric('audience_total',current['audience']), metric('consent_current',current['consent']), metric('new_users',new,prev_new)]
    series_start = max(start, end-timedelta(days=90))
    rows = await activity(conn, max(series_start if period=='all' else start, coverage), end)
    if period=='all':
        # All-time identities and receipts come from the deduplicated compact projection.
        projection = await conn.fetch('SELECT user_id,channel,event_count FROM user_activity_first_seen LIMIT 200001')
        if len(projection)>ROW_LIMIT:
            raise OverflowError('Audience source budget exceeded')
        observed = counts(projection)
        observed['event_count'] = sum(r['event_count'] for r in projection)
        prev = None
    else:
        observed = counts(rows)
        prev = counts(await activity(conn, old_start, start)) if old_start>=coverage else None
    complete = start>=coverage
    for name,value in observed.items():
        values.append(metric(name,value if complete else None,prev[name] if prev else None,
            observed=value,complete=complete,unit='events' if name=='event_count' else 'users'))
    day = end.astimezone(zone).replace(hour=0,minute=0,second=0,microsecond=0).astimezone(UTC)
    dau = counts(await activity(conn,max(day,coverage),end))['active_users']
    previous_day = (day.astimezone(zone)-timedelta(days=1)).astimezone(UTC)
    prev_dau = counts(await activity(conn,previous_day,day))['active_users'] if previous_day>=coverage else None
    values.append(metric('dau',dau if day>=coverage else None,prev_dau,observed=dau,complete=day>=coverage))
    # Hourly rolling 24h, calendar-day buckets otherwise. Labels include timezone offset.
    hourly = end-start <= timedelta(days=1)
    cursor = series_start.astimezone(zone).replace(minute=0,second=0,microsecond=0)
    if not hourly:
        cursor=cursor.replace(hour=0)
    series=[]
    while cursor.astimezone(UTC)<end:
        following = (cursor.astimezone(UTC)+timedelta(hours=1)).astimezone(zone) if hourly else cursor+timedelta(days=1)
        left,right=max(cursor.astimezone(UTC),series_start),min(following.astimezone(UTC),end)
        bucket=[r for r in rows if left<=r['occurred_at']<right]
        known=left>=coverage
        series.append({'at':cursor.isoformat(),'to':right.isoformat(),
          'partial':left<coverage<right,'values':{k:str(v) if known else None for k,v in counts(bucket).items() if k!='event_count'},
          'observed':{k:str(v) for k,v in counts(bucket).items() if k!='event_count'}})
        cursor=following
    finance=await read_statistics_finance(conn,start,end,currency=query.get('currency'))
    values.append(metric('paying_users',None if finance['paying_users'] is None else int(finance['paying_users'])))
    return {'as_of':now.isoformat(),'period':period,'from':start.isoformat(),'to':end.isoformat(),
      'timezone':str(zone),'coverage_start':coverage.isoformat(),'values':values,'series':series,
      'series_from':series_start.isoformat(),'series_to':end.isoformat(),'financial':finance,'jobs':await job_breakdown(conn,start,end),
      'definitions':{
        'audience_total':'Текущие профили с общей идентичностью, включая заблокированные; не исторический срез.',
        'consent_current':'Текущая версия согласия; один внутренний пользователь независимо от числа идентичностей.',
        'new_users':'Созданные профили за [from,to); история по users.created_at.',
        'activity':'Допущенный личный ввод/нажатие в боте и успешный новый вход MiniApp. Не результат генерации. Polling, health, восстановление сессии и платёжные уведомления исключены.',
        'dau':'Уникальные активные с начала календарного дня выбранной timezone до to.',
        'comparison':'Предыдущий равный интервал; для DAU предыдущий календарный день. Нулевая база и неизвестная история: н/д.',
        'coverage':'До coverage_start нет достоверной истории активности. Н/д — неполный период; observed — только наблюдаемая часть.',
        'financial':'Подтверждённое происхождение платежей; без конвертации валют. Legacy без real/test provenance — unknown.'}}

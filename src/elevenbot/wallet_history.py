"""Telegram descriptions of immutable wallet movements."""
from datetime import datetime, timezone

LABELS = {
    'payment': 'Пополнение', 'topup': 'Пополнение',
    'demo_grant': 'Демо-начисление', 'pilot_grant': 'Тестовое начисление',
    'manual_credit': 'Ручное промо-начисление',
    'reserve': 'В резерв под задание', 'task_reserve': 'В резерв под задание',
    'capture': 'Списано из резерва за задание', 'task_capture': 'Списано из резерва за задание',
    'release': 'Возвращено из резерва', 'task_release': 'Возвращено из резерва',
    'refund_hold': 'В резерв для возврата платежа', 'refund_release': 'Резерв возврата снят',
    'refund': 'Возврат платежа из резерва', 'topup_reversal': 'Отмена пополнения',
    'topup_debt_repay': 'Погашение задолженности', 'task_refund': 'Возврат за задание',
    'referral_reward': 'Реферальное начисление',
    'referral_reversal': 'Корректировка реферального начисления',
    'referral_debt_repay': 'Погашение реферального долга',
}


def _signed_str(da, dr=0):
    da_i = int(da or 0)
    dr_i = int(dr or 0)
    val = da_i if da_i != 0 else dr_i
    return f'+{val}' if val > 0 else str(val)


def _format_utc(value, *, fmt='%d.%m.%Y %H:%M'):
    if isinstance(value, str):
        raw = value[:-1] + '+00:00' if value.endswith('Z') else value
        dt = datetime.fromisoformat(raw)
    else:
        dt = value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime(fmt)


def history_screen(operations, page):
    lines = ['История операций · токены']
    detail_rows = []
    for row in operations[:10]:
        row_map = dict(row)
        kind = row_map['kind']
        label = LABELS.get(kind, kind)
        task_val = row_map.get('task') or row_map.get('task_quote_id') or row_map.get('job_id')
        task = f" · задание {str(task_val)[:8]}" if task_val else ''
        amount = abs(row_map.get('da') or row_map.get('dr') or 0)
        ts_str = _format_utc(row_map['created_at'])
        lines.append(f"{ts_str} UTC · {label}: {amount}{task}")
        op_id = row_map.get('ledger_id') or row_map.get('id')
        if op_id is not None:
            signed = row_map.get('signed_amount') or _signed_str(row_map.get('da', 0), row_map.get('dr', 0))
            short_date = _format_utc(row_map['created_at'], fmt='%d.%m %H:%M')
            btn_text = f"{short_date} · {label} · {signed}"
            if len(btn_text) > 60:
                btn_text = btn_text[:59] + '…'
            detail_rows.append([(btn_text, f'wdetail:{op_id}:{page}')])
    if not operations:
        lines.append('Операций пока нет.')
    nav = []
    if page:
        nav.append(('← Предыдущие', f'walletlog:{page-1}'))
    if len(operations) > 10:
        nav.append(('Далее →', f'walletlog:{page+1}'))
    rows = [*detail_rows]
    if nav:
        rows.append(nav)
    rows.append([('← К балансу', 'section:2')])
    return '\n'.join(lines), rows


def operation_detail_screen(op_row, *, back_route='walletlog:0', tz='UTC'):
    """Render TG56 owned ledger operation detail without secrets or foreign actors."""
    row = dict(op_row)
    op_id = row.get('ledger_id') or row.get('id')
    ref = str(op_id)[:8] if op_id else str(row.get('source_ref') or '—')[:16]
    kind = row.get('kind') or ''
    op_type = row.get('label') or LABELS.get(kind, kind or 'Операция')
    signed = row.get('signed_amount') or _signed_str(row.get('da', 0), row.get('dr', 0))
    date_str = _format_utc(row['created_at']) if row.get('created_at') is not None else '—'

    source_ref = row.get('source_ref')
    if row.get('task_quote_id') or row.get('job_id') or row.get('task'):
        task_id = row.get('task_quote_id') or row.get('job_id') or row.get('task')
        reason = f'задание {str(task_id)[:8]}'
    elif row.get('payment_id'):
        reason = f"платёж {str(row['payment_id'])[:8]}"
    elif source_ref:
        reason = str(source_ref)[:48]
    else:
        reason = op_type

    lines = [
        f'Операция {ref}',
        f'Тип: {op_type}.',
        f'Сумма: {signed} токенов.',
        f'Дата: {date_str} ({tz}).',
        'Статус: Проведена.',
        f'Основание: {reason}.',
    ]
    rows = [[('← К истории', back_route)]]
    return '\n'.join(lines), rows

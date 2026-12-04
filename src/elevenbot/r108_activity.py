"""Three concrete receipts, not an extensible analytics collector.

Bot: admitted human private input accepted for processing (not business success).
App: successful fresh native session exchange, not GET/polling/session restore.
The caller supplies the existing action transaction; receipts and projection commit together.
"""


async def record_event(conn, user, channel, event_type, source_id):
    row = await conn.fetchrow('''
      INSERT INTO meaningful_events(source_id,user_id,channel,event_type)
      SELECT $1,id,$3,$4 FROM users WHERE id=$2 AND NOT blocked
      ON CONFLICT(source_id) DO NOTHING RETURNING occurred_at
    ''', source_id, user, channel, event_type)
    if row is None:
        return False
    await conn.execute('''
      INSERT INTO user_activity_first_seen VALUES($1,$2,$3,$3,1)
      ON CONFLICT(user_id,channel) DO UPDATE SET
       first_event_at=least(user_activity_first_seen.first_event_at,excluded.first_event_at),
       last_event_at=greatest(user_activity_first_seen.last_event_at,excluded.last_event_at),
       event_count=user_activity_first_seen.event_count+1
    ''', user, channel, row['occurred_at'])
    return True


def bot_event_type(update):
    if update.pre_checkout_query:
        return None
    if update.message:
        message = update.message
        if message.successful_payment or message.refunded_payment:
            return None
        text = (message.text or '').strip().split(maxsplit=1)
        command = text[0].lower().partition('@')[0] if text else ''
        if command in ('/health', '/status'):
            return None
        # Service messages are not human input. No payload is persisted.
        if message.text or message.caption or message.photo or message.document or message.voice or message.audio or message.video:
            return 'bot.input'
    if update.callback_query:
        data = update.callback_query.data or ''
        if not data or data.startswith(('status:', 'poll:', 'refresh:')):
            return None
        return 'bot.callback'
    return None

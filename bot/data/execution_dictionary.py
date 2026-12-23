"""The text most execution records share, so a stored one only spells out what differs.

A record can only be read with the dictionary it was written with, so this text never
changes in place: a new one goes next to it, and this one stays until the records it
wrote expire. A field missing from it only compresses less.
"""

EXECUTION_DICTIONARY: bytes = (
    # What only some records carry: a failure, its retry, a call to an upstream API.
    rb'"platform":"discord","platform":"telegram","chat_type":"private","outcome":"bot_error",'
    rb'"outcome":"unexpected_error","failure":{"type":"ExternalServiceError","message":"",'
    rb'"stack":"ExternalServiceError\n  bot/domain/commands/base.py: in run'
    rb'\n  bot/domain/commands/base.py: in _run\n  bot/domain/services/'
    rb'\n  bot/infrastructure/http_client.py: in get\n  httpx/_client.py:",'
    rb'"frame":{"function":"","line":1,"arguments":{"":"<str len=","":"<NoneType>"}}}},'
    rb'"level":"warning","event":"upstream_failed","fields":{"status_code":"'
    rb'"level":"warning","event":"command_retry_scheduled","fields":{"attempts":"1"}}'
    rb'{"name":",commands.retry.5s send","status":"ERROR","outcome":"external_error",'
    rb'{"name":"GET","span_id":"","status":"UNSET","attributes":{"http.method":"GET",'
    rb'"http.url":"https://","server.address":"","http.status_code":"200"}},'
    # What every record carries, in the order CommandTrail writes it.
    rb'{"platform":"whatsapp","chat_type":"group","chat":"","sender":"","message_id":"3EB0",'
    rb'"correlation_id":"","attempt":1,"received_at":"202+00:00","execution":{"command":"'
    rb'","text":",","flags":[],"options":{},"args":"","started_at":"202+00:00",'
    rb'"finished_at":"202+00:00","duration_ms":0,"outcome":"success","trace_id":"",'
    rb'"failure":null},"spans":[{"name":"command.run","span_id":"","parent_id":"",'
    rb'"start_ns":1,"end_ns":1,"status":"UNSET","attributes":{"command.name":"",'
    rb'"platform":"whatsapp","chat_type":"group","command.outcome":"success"}},'
    rb'{"name":"resenhazord.events,reply.whatsapp send","span_id":"","parent_id":"",'
    rb'"start_ns":,"end_ns":,"status":"UNSET","attributes":{"messaging.conversation_id":""}},'
    rb'{"name":"command.handle","span_id":"","parent_id":null,"start_ns":,"end_ns":,'
    rb'"status":"UNSET","attributes":{"command.outcome":"success"}}],"spans_dropped":0,'
    rb'"logs":[{"timestamp":"202Z","level":"info","event":"command_completed",'
    rb'"fields":{"command":"","platform":"whatsapp","chat_type":"group","chat":"",'
    rb'"outcome":"success","error_type":"None","duration_ms":"0"}}],"logs_dropped":0,'
    rb'"host":{"rss_bytes":,"loop_lag_ms":0.0,"in_flight":1},"replies":{"3EB0":"'
)

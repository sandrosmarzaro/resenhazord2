import httpx
import respx

from scripts.sentry_issues import SentrySettings, new_issues

_API = 'https://sentry.io/api/0'
_ISSUES = f'{_API}/projects/smarzaro/resenhazord2/issues/'
_LATEST = f'{_API}/organizations/smarzaro/issues/7899165545/events/latest/'
_SETTINGS = SentrySettings(sentry_auth_token='t')


def _issue(title: str = 'RuntimeError: ffmpeg failed') -> dict:
    return {
        'id': '7899165545',
        'shortId': 'RESENHAZORD2-4C',
        'title': title,
        'culprit': 'bot.infrastructure.outside.child_process in run_process',
        'permalink': 'https://smarzaro.sentry.io/issues/7899165545/',
        'level': 'error',
        'priority': 'high',
        'count': '2',
        'firstSeen': '2026-12-14T13:59:34.193483Z',
        'lastSeen': '2026-12-15T01:43:48Z',
    }


def _frame(module: str, line: int, function: str, *, in_app: bool = True) -> dict:
    return {'module': module, 'lineNo': line, 'function': function, 'inApp': in_app}


def _event(value: str = "Unrecognized option 'vsync'.") -> dict:
    frames = [
        _frame('asyncio.runners', 118, 'run', in_app=False),
        _frame('bot.domain.commands.media.sticker', 100, 'execute'),
        _frame('bot.infrastructure.outside.child_process', 38, 'run_process'),
    ]
    exception = {'type': 'RuntimeError', 'value': value, 'stacktrace': {'frames': frames}}
    return {
        'entries': [
            {'type': 'breadcrumbs', 'data': {'values': [{'message': 'chat=5511999999999'}]}},
            {'type': 'exception', 'data': {'values': [exception]}},
        ],
        'message': "{'jid': '253278650671105@lid', 'sender': '253278650671105@lid'}",
        'tags': [{'key': 'environment', 'value': 'production'}],
    }


def _sentry(issue: dict, event: dict) -> None:
    respx.get(_ISSUES).mock(return_value=httpx.Response(200, json=[issue]))
    respx.get(_LATEST).mock(return_value=httpx.Response(200, json=event))


class TestQuery:
    @respx.mock
    def test_asks_for_unresolved_high_priority_issues_seen_today_in_production(self):
        route = respx.get(_ISSUES).mock(return_value=httpx.Response(200, json=[]))

        new_issues(_SETTINGS)

        assert dict(route.calls.last.request.url.params) == {
            'query': 'is:unresolved issue.priority:high lastSeen:-24h',
            'environment': 'production',
        }

    @respx.mock
    def test_shows_the_latest_production_event(self):
        respx.get(_ISSUES).mock(return_value=httpx.Response(200, json=[_issue()]))
        route = respx.get(_LATEST).mock(return_value=httpx.Response(200, json=_event()))

        new_issues(_SETTINGS)

        assert dict(route.calls.last.request.url.params) == {'environment': 'production'}


class TestTitle:
    @respx.mock
    def test_leads_with_the_short_id(self):
        _sentry(_issue(), _event())

        assert new_issues(_SETTINGS)[0].title == 'RESENHAZORD2-4C: RuntimeError: ffmpeg failed'

    @respx.mock
    def test_hides_a_phone_number(self):
        _sentry(_issue('ValueError: no chat 5511999999999'), _event())

        assert '5511999999999' not in new_issues(_SETTINGS)[0].title


class TestBody:
    @respx.mock
    def test_links_the_sentry_issue(self):
        _sentry(_issue(), _event())

        assert 'https://smarzaro.sentry.io/issues/7899165545/' in new_issues(_SETTINGS)[0].body

    @respx.mock
    def test_shows_the_exception(self):
        _sentry(_issue(), _event())

        assert "RuntimeError: Unrecognized option 'vsync'." in new_issues(_SETTINGS)[0].body

    @respx.mock
    def test_leaves_out_an_empty_culprit(self):
        _sentry({**_issue(), 'culprit': ''}, _event())

        assert '``' not in new_issues(_SETTINGS)[0].body.split('\n\n')

    @respx.mock
    def test_shows_only_the_bots_own_frames_innermost_last(self):
        _sentry(_issue(), _event())

        body = new_issues(_SETTINGS)[0].body

        assert (
            'bot.domain.commands.media.sticker:100 in execute\n'
            'bot.infrastructure.outside.child_process:38 in run_process'
        ) in body
        assert 'asyncio' not in body

    @respx.mock
    def test_keeps_the_end_of_a_long_exception_message(self):
        banner = 'ffmpeg version 9.1\n' + 'x' * 5000
        _sentry(_issue(), _event(f"{banner}\nUnrecognized option 'vsync'."))

        assert "Unrecognized option 'vsync'." in new_issues(_SETTINGS)[0].body

    @respx.mock
    def test_hides_a_phone_number_in_the_exception(self):
        _sentry(_issue(), _event('no chat 5511999999999'))

        assert '5511999999999' not in new_issues(_SETTINGS)[0].body

    @respx.mock
    def test_leaves_out_the_log_message_and_breadcrumbs(self):
        _sentry(_issue(), _event())

        body = new_issues(_SETTINGS)[0].body

        assert ('253278650671105' not in body, 'chat=' not in body) == (True, True)

    @respx.mock
    def test_a_message_with_backticks_stays_inside_its_code_block(self):
        _sentry(_issue(), _event('```\n@sandrosmarzaro **pwned**'))

        assert (
            '````\nRuntimeError: ```\n@sandrosmarzaro **pwned**\n````'
            in new_issues(_SETTINGS)[0].body
        )

import httpx
import pytest

from bot.domain.shared.transient_errors import is_transient


def _status_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request('GET', 'https://api.example.com')
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError('failed', request=request, response=response)


class TestIsTransient:
    @pytest.mark.parametrize(
        'error',
        [
            httpx.ReadTimeout('slow'),
            httpx.ConnectTimeout('slow'),
            httpx.ConnectError('down'),
            _status_error(500),
            _status_error(503),
            ExceptionGroup('downloads', [ValueError('bad'), httpx.ReadTimeout('slow')]),
        ],
    )
    def test_upstream_outage_is_transient(self, error):
        assert is_transient(error) is True

    @pytest.mark.parametrize(
        'error',
        [
            _status_error(404),
            _status_error(429),
            ValueError('bad payload'),
            ExceptionGroup('downloads', [_status_error(404)]),
        ],
    )
    def test_request_or_payload_failure_is_not_transient(self, error):
        assert is_transient(error) is False

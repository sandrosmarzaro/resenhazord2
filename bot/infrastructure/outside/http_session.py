import httpx
lazy from httpx_retries import Retry, RetryTransport  # type: ignore[syntax]


class HttpSession:
    _client: httpx.AsyncClient | None = None
    _TIMEOUT = httpx.Timeout(30.0, connect=5.0)
    # No read timeout here: a hanging upstream would hold its command for four reads of 30 s.
    _RETRYABLE_ERRORS = (httpx.ConnectTimeout, httpx.NetworkError, httpx.RemoteProtocolError)

    @classmethod
    def client(cls) -> httpx.AsyncClient:
        if cls._client is None:
            retry = Retry(
                total=3,
                backoff_factor=0.5,
                status_forcelist=[502, 503, 504],
                retry_on_exceptions=cls._RETRYABLE_ERRORS,
            )
            transport = RetryTransport(retry=retry)
            cls._client = httpx.AsyncClient(
                timeout=cls._TIMEOUT, transport=transport, follow_redirects=True
            )
        return cls._client

    @classmethod
    def reset(cls) -> None:
        cls._client = None

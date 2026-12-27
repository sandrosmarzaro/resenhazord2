# External API Integration

1. **Test APIs first** — curl endpoints before implementing to check response format, latency, and payload size
2. **Read API docs fully** — look for simpler endpoints (e.g., `/random/card` instead of multi-step fetch), recommended formats (webp vs png), and asset URL construction rules
3. **Pre-download media as buffers** — use `AxiosClient.getBuffer()` + `Reply.to(data).imageBuffer()` so download errors are caught inside the command's try-catch, not in `sendMessages()` which only has the generic CommandHandler error handler
4. **Mind the retries on slow APIs** — `HttpClient` retries a GET (never a POST) three times on connect errors and 502/503/504, with exponential backoff, which multiplies latency. A read timeout (30 s) is not retried, so a hanging API fails once instead of holding the command for minutes
5. **Prefer small formats** — use webp over png for images (can be 10x+ smaller); check API docs for recommended formats
6. **Set realistic timeouts** — consider production server latency, not local; production servers may have higher latency to external APIs
7. **Test media/asset URLs with curl — not just the API endpoint** — APIs often return
   asset URLs (images, audio) served by a CDN that requires extra headers the API call
   does not. Test the asset URL directly with and without `Referer`, `Origin`, and
   `Authorization` headers. CDNs commonly require `Referer` to the source site
   (e.g., `Referer: https://hitomi.la/` for hitomi CDN). A 404 on the asset after a
   successful API response is the signature of a missing header.

   ```bash
   # Without headers (will 404 on many CDNs):
   curl -I "<asset-url>"
   # With Referer:
   curl -I -H "Referer: https://example.com/" "<asset-url>"
   ```

8. **Verify fallback sources independently** — if a scraper has a primary + fallback
   path (try A, catch → try B), test B in isolation _before_ shipping. A broken fallback
   that swallows all errors and exhausts retries is worse than no fallback: it silently
   delays the real error. If the fallback source is known-broken (e.g. nhentai.xxx API),
   either remove it or gate it behind a guard that throws immediately.

9. **Log a swallowed failure as `upstream_failed`** — a command that answers "não
   achei" instead of raising logs `upstream_failed` with `upstream=<host or provider>`:
   `logger.exception` when the command gives up, `logger.warning` when it degrades (a
   missing image, untranslated text, a fallback source). Loki can then alert per
   upstream, and the contract tests below fail on the same event.

10. **Add a contract call** — every command that reaches a new upstream gets one row in
    `tests/integration/external/test_command_contracts.py`, with the setting that holds
    its key when it needs one. The row runs the real command and fails when it logs an
    error or `upstream_failed`. Run them with `uv run task test:external`. The
    `external-contracts` workflow runs them every night and retries the failures once.
    A call that fails two nights in a row gets its own issue labelled `external-api`.
    It is not a PR gate. Keyed calls skip until their key is a repo secret.

11. **Let a transient failure through** — `Command.run` turns a 5xx, timeout or connect
    error into `ExternalServiceError`. The broker then runs the command again 5 s and
    30 s later, and only sends the user that error's message when the last run fails. A command that catches upstream failures to
    answer a fallback re-raises when `is_transient(error)` (`bot/domain/shared/transient_errors.py`)
    is true, and keeps the fallback for 4xx and empty results.

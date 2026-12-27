import http
import http.server
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from fnmatch import fnmatch
from functools import partial
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
PRODUCTION_API = 'https://resenhazord-api.smarzaro.dev'
START_TIMEOUT_SECONDS = 60
STOP_TIMEOUT_SECONDS = 10


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


@contextmanager
def bot_process(workdir: Path, port: int, settings: dict[str, str]) -> Iterator[None]:
    # Away from the repo root, whose .env points at production, and with none of this
    # shell's variables, which may too.
    environment = {'PATH': os.environ['PATH'], 'PYTHONPATH': str(REPO_ROOT), **settings}
    log = workdir / 'bot.log'
    command = [sys.executable, '-m', 'uvicorn', 'bot.main:app', '--port', str(port)]
    with log.open('wb') as output:
        process = subprocess.Popen(
            command, cwd=workdir, env=environment, stdout=output, stderr=subprocess.STDOUT
        )
        try:
            _wait_until_connected(process, log)
            yield
        finally:
            process.terminate()
            try:
                process.wait(STOP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def _wait_until_connected(process: subprocess.Popen[bytes], log: Path) -> None:
    # /health answers before the queue is connected, so wait for WhatsApp's own line.
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while 'platform_up' not in log.read_text():
        if process.poll() is not None or time.monotonic() > deadline:
            message = f'the bot did not start:\n{log.read_text()}'
            raise RuntimeError(message)
        time.sleep(0.1)


def build_panel(outdir: Path, api_origin: str) -> None:
    command = ['bun', 'run', 'build', '--outDir', str(outdir), '--emptyOutDir']
    environment = {**os.environ, 'VITE_API_ORIGIN': api_origin}
    subprocess.run(command, cwd=REPO_ROOT / 'web', env=environment, check=True)


class _Pages(http.server.SimpleHTTPRequestHandler):
    # As Cloudflare Pages: the files, _redirects, 404.html for the rest, and _headers on all.
    def __init__(self, *args, api_origin: str, **kwargs) -> None:
        self._api_origin = api_origin
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        root = Path(self.directory)
        path = self.path.partition('?')[0]
        if any(fnmatch(path, rule) for rule in self._rules()):
            self.path = '/app.html'
        elif path != '/' and not Path(self.translate_path(path)).is_file():
            self.send_response(http.HTTPStatus.NOT_FOUND)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write((root / '404.html').read_bytes())
            return
        super().do_GET()

    def _rules(self) -> list[str]:
        rules = (Path(self.directory) / '_redirects').read_text().splitlines()
        return [rule.split()[0] for rule in rules]

    def end_headers(self) -> None:
        for line in (Path(self.directory) / '_headers').read_text().splitlines():
            if line.startswith('  '):
                name, _, value = line.strip().partition(': ')
                self.send_header(name, value.replace(PRODUCTION_API, self._api_origin))
        super().end_headers()

    def log_message(self, *args) -> None:
        pass


@contextmanager
def pages_server(directory: Path, port: int, api_origin: str) -> Iterator[None]:
    handler = partial(_Pages, directory=str(directory), api_origin=api_origin)
    with http.server.ThreadingHTTPServer(('127.0.0.1', port), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield
        finally:
            server.shutdown()

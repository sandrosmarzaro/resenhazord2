"""Stands in for the third-party APIs during a load test (docs/load-testing.md).

The bot reaches it through compose network aliases named after the real hosts, over TLS
signed by a CA made here at startup, so the bot runs unchanged. HTTPS answers the API
hosts, plain HTTP serves the media ,dl downloads. STUB_ERROR_RATE and STUB_TIMEOUT_RATE
turn that share of requests into a 503 or a hang past the bot's read timeout.
"""

import asyncio
import datetime as dt
import json
import os
import random
import subprocess
from http import HTTPStatus
from pathlib import Path

import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from PIL import Image
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Host, Route, Router

FIXTURES = Path(__file__).parent / 'fixtures'
CERTS = Path(os.environ.get('STUB_CERTS', '/certs'))
WORK = Path('/tmp/stub')
API_HOSTS = (
    'api.alquran.cloud',
    'pokeapi.co',
    'raw.githubusercontent.com',
    'scanner.tradingview.com',
)
ERROR_RATE = float(os.environ.get('STUB_ERROR_RATE') or 0)
TIMEOUT_RATE = float(os.environ.get('STUB_TIMEOUT_RATE') or 0)
# Past HttpClient's 30 s read timeout, so the bot gives up before the stub answers.
HANG_SECONDS = float(os.environ.get('STUB_HANG_SECONDS') or 35)
# A real API answers in tens to hundreds of milliseconds, not instantly.
LATENCY_MS = (50, 250)
# Each clip is DURATION seconds of a test pattern with a tone, H.264 and AAC in mp4.
CLIPS = {'short.mp4': ('640x360', 5), 'long.mp4': ('854x480', 30)}
ARTWORK_SIDE = 475
CERT_DAYS = 2
CERT_BACKDATE = dt.timedelta(minutes=5)
HTTPS_PORT = 443
HTTP_PORT = 80
MS_PER_SECOND = 1000


def _json(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


QURAN = _json('quran_ayah.json')
POKEMON = _json('pokemon.json')
TRADINGVIEW = _json('tradingview_america.json')


async def quran(_request: Request) -> Response:
    return JSONResponse(QURAN)


async def pokemon(request: Request) -> Response:
    pokemon_id = int(request.path_params['pokemon_id'])
    artwork = POKEMON['sprites']['other']['official-artwork']['front_default']
    body = {**POKEMON, 'id': pokemon_id}
    body['sprites'] = {
        **POKEMON['sprites'],
        'other': {'official-artwork': {'front_default': artwork.replace('25', str(pokemon_id))}},
    }
    return JSONResponse(body)


async def artwork(_request: Request) -> Response:
    return FileResponse(WORK / 'artwork.png', media_type='image/png')


async def tradingview_scan(request: Request) -> Response:
    columns = (await request.json())['columns']
    rows = [
        {'s': symbol, 'd': [values[column] for column in columns]}
        for symbol, values in TRADINGVIEW.items()
    ]
    return JSONResponse({'totalCount': len(rows), 'data': rows})


async def media(request: Request) -> Response:
    name = request.path_params['name']
    if name not in CLIPS:
        return Response(status_code=HTTPStatus.NOT_FOUND)
    return FileResponse(WORK / name, media_type='video/mp4')


async def health(_request: Request) -> Response:
    return Response('ok')


class Faults:
    """Delays every request a little, and fails or hangs the configured share of them."""

    def __init__(self, app: Starlette) -> None:
        self._app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope['type'] != 'http' or scope['path'] == '/health':
            await self._app(scope, receive, send)
            return
        await asyncio.sleep(random.uniform(*LATENCY_MS) / MS_PER_SECOND)
        roll = random.random()
        if roll < ERROR_RATE:
            failure = JSONResponse({'error': 'injected'}, HTTPStatus.SERVICE_UNAVAILABLE)
            await failure(scope, receive, send)
            return
        if roll < ERROR_RATE + TIMEOUT_RATE:
            await asyncio.sleep(HANG_SECONDS)
            await Response(status_code=HTTPStatus.GATEWAY_TIMEOUT)(scope, receive, send)
            return
        await self._app(scope, receive, send)


APP = Faults(
    Starlette(
        routes=[
            Route('/health', health),
            Host(
                'api.alquran.cloud',
                Router([Route('/v1/ayah/{ayah:int}/editions/{editions}', quran)]),
            ),
            Host('pokeapi.co', Router([Route('/api/v2/pokemon/{pokemon_id:int}', pokemon)])),
            Host(
                'raw.githubusercontent.com',
                Router([Route('/PokeAPI/sprites/master/{path:path}', artwork)]),
            ),
            Host(
                'scanner.tradingview.com',
                Router([Route('/america/scan', tradingview_scan, methods=['POST'])]),
            ),
            Host('media.load.test', Router([Route('/{name}', media)])),
        ]
    )
)


def _key_usage(**granted: bool) -> x509.KeyUsage:
    usages = (
        'digital_signature',
        'content_commitment',
        'key_encipherment',
        'data_encipherment',
        'key_agreement',
        'key_cert_sign',
        'crl_sign',
        'encipher_only',
        'decipher_only',
    )
    return x509.KeyUsage(**{usage: granted.get(usage, False) for usage in usages})


def _certificate(subject: str, key, issuer, issuer_key) -> x509.Certificate:
    # No issuer: a self-signed CA.
    ca = issuer is None
    now = dt.datetime.now(dt.UTC)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)])
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(issuer.subject if issuer else name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - CERT_BACKDATE)
        .not_valid_after(now + dt.timedelta(days=CERT_DAYS))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()),
            critical=False,
        )
    )
    if ca:
        usage = _key_usage(digital_signature=True, key_cert_sign=True, crl_sign=True)
        return builder.add_extension(usage, critical=True).sign(issuer_key, hashes.SHA384())
    usage = _key_usage(digital_signature=True)
    names = [x509.DNSName(host) for host in API_HOSTS]
    return (
        builder.add_extension(usage, critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(
            x509.SubjectAlternativeName(names),
            critical=False,
        )
        .sign(issuer_key, hashes.SHA384())
    )


def _write_certificates() -> tuple[Path, Path]:
    ca_key = ec.generate_private_key(ec.SECP384R1())
    ca = _certificate('resenhazord2 load test CA', ca_key, None, ca_key)
    server_key = ec.generate_private_key(ec.SECP384R1())
    server = _certificate('load stub', server_key, ca, ca_key)
    # Only the CA certificate leaves this container; the keys stay in its /tmp.
    CERTS.mkdir(parents=True, exist_ok=True)
    (CERTS / 'ca.pem').write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    key_file, cert_file = WORK / 'server-key.pem', WORK / 'server.pem'
    key_file.write_bytes(
        server_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    cert_file.write_bytes(server.public_bytes(serialization.Encoding.PEM))
    return key_file, cert_file


def _write_media() -> None:
    # A Mandelbrot set compresses about as well as real artwork, unlike noise.
    plane = Image.effect_mandelbrot((ARTWORK_SIDE, ARTWORK_SIDE), (-2.0, -1.5, 1.0, 1.5), 64)
    Image.merge('RGBA', (plane, plane.rotate(90), plane.rotate(180), plane)).save(
        WORK / 'artwork.png'
    )
    for name, (size, seconds) in CLIPS.items():
        subprocess.run(
            [
                'ffmpeg', '-loglevel', 'error', '-y',
                '-f', 'lavfi', '-i', f'testsrc2=size={size}:rate=30',
                '-f', 'lavfi', '-i', 'sine=frequency=440',
                '-t', str(seconds), '-c:v', 'libx264', '-preset', 'veryfast',
                '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart',
                str(WORK / name),
            ],
            check=True,
        )  # fmt: skip


async def serve(key_file: Path, cert_file: Path) -> None:
    https = uvicorn.Config(
        APP,
        host='0.0.0.0',
        port=HTTPS_PORT,
        ssl_keyfile=str(key_file),
        ssl_certfile=str(cert_file),
        log_level='warning',
    )
    http = uvicorn.Config(APP, host='0.0.0.0', port=HTTP_PORT, log_level='warning')
    await asyncio.gather(uvicorn.Server(https).serve(), uvicorn.Server(http).serve())


if __name__ == '__main__':
    WORK.mkdir(parents=True, exist_ok=True)
    _write_media()
    asyncio.run(serve(*_write_certificates()))

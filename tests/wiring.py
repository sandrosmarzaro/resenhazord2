from bot.composition.commands import mongo_stores
from bot.composition.container import Container
from bot.infrastructure.mongo.idempotent_counter import IdempotentCounter
from bot.infrastructure.outside.child_process import run_process
from bot.infrastructure.outside.http_client import HttpClient
from bot.infrastructure.outside.http_downloads import HttpDownloads
from bot.ports.outside.download_port import DownloadPort
from bot.ports.outside.http_port import HttpPort
from bot.ports.outside.process_port import ProcessPort
from bot.settings import Settings


def wired[T](cls: type[T], **values: object) -> T:
    defaults = Settings.model_construct().model_dump() | {
        'nargas_counter': IdempotentCounter('borges', 'nargas')
    }
    outside = {HttpPort: HttpClient(), DownloadPort: HttpDownloads(), ProcessPort: run_process}
    return Container(outside | mongo_stores(), defaults | values).build(cls)

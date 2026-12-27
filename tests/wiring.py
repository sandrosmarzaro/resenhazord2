from bot.composition.commands import mongo_stores
from bot.composition.container import Container
from bot.infrastructure.mongo.idempotent_counter import IdempotentCounter
from bot.infrastructure.outside.child_process import run_process
from bot.infrastructure.outside.http_client import HttpClient
from bot.ports.outside.download_port import DownloadPort
from bot.ports.outside.http_port import HttpPort
from bot.ports.outside.process_port import ProcessPort
from bot.settings import Settings


def wired[T](cls: type[T], **values: object) -> T:
    defaults = Settings.model_construct().model_dump() | {
        'nargas_counter': IdempotentCounter('borges', 'nargas')
    }
    http = HttpClient()
    instances = {HttpPort: http, DownloadPort: http, ProcessPort: run_process} | mongo_stores()
    return Container(instances, defaults | values).build(cls)

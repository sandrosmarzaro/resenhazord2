from bot.composition.container import Container
from bot.infrastructure.child_process import run_process
from bot.infrastructure.http_client import HttpClient
from bot.ports.http_port import HttpPort
from bot.ports.process_port import ProcessPort
from bot.settings import Settings


def wired[T](cls: type[T], **values: object) -> T:
    defaults = Settings.model_construct().model_dump()
    instances = {HttpPort: HttpClient(), ProcessPort: run_process}
    return Container(instances, defaults | values).build(cls)

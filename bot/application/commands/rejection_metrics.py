from opentelemetry import metrics

_rejections = metrics.get_meter(__name__).create_counter(
    'command.rejections', unit='1', description='Matched commands the gate refused to run'
)


def record_rejection(reason: str, command: str, scope: str) -> None:
    _rejections.add(1, {'reason': reason, 'command.name': command, 'command.scope': scope})

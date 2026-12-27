from opentelemetry import metrics

_minors_dropped = metrics.get_meter(__name__).create_counter(
    'compliance.minors_dropped', unit='1', description='NSFW items dropped by the minors filter'
)


def record_minors_drop(source: str) -> None:
    _minors_dropped.add(1, {'source': source})

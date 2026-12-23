import pytest

pytestmark = pytest.mark.container

PRINT_IMPLEMENTATION = """
from google.protobuf.internal import api_implementation
print(api_implementation.Type())
"""


class TestTelemetryEncoder:
    def test_protobuf_runs_on_its_c_extension(self, core_container) -> None:
        implementation = core_container.python(PRINT_IMPLEMENTATION)

        assert implementation.strip() == b'upb'

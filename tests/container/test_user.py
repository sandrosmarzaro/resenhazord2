import pytest

pytestmark = pytest.mark.container

PRINT_IDS = """
import os
print(os.getuid(), os.getgid())
"""


class TestRuntimeUser:
    def test_ids_match_the_owner_of_the_mounted_secrets(self, core_container) -> None:
        ids = core_container.python(PRINT_IDS)

        assert ids.split() == [b'101', b'102']

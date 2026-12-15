import subprocess
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer

# The image the core node runs, built from this checkout. The Dockerfile's cache mounts
# need BuildKit, which the docker CLI uses and testcontainers' DockerImage does not.
CORE_IMAGE = 'resenhazord2-core:container-test'
REPO_ROOT = Path(__file__).parents[2]


class CoreContainer:
    def __init__(self, container: DockerContainer) -> None:
        self._container = container

    def python(self, code: str) -> bytes:
        exit_code, (stdout, stderr) = self._container.get_wrapped_container().exec_run(
            ['python', '-c', code], demux=True
        )
        assert exit_code == 0, (stderr or b'').decode()
        return stdout or b''


@pytest.fixture(scope='session')
def core_container():
    subprocess.run(['docker', 'build', '--quiet', '--tag', CORE_IMAGE, REPO_ROOT], check=True)
    with DockerContainer(CORE_IMAGE).with_command('sleep infinity') as container:
        yield CoreContainer(container)

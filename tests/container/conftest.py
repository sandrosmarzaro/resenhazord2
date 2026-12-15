import subprocess
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer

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
    # The image the core node runs, built from this checkout. The Dockerfile's cache mounts
    # need BuildKit, which the docker CLI uses and testcontainers' DockerImage does not. By
    # ID, not a tag, so another checkout building at the same time can't swap it.
    build = ['docker', 'build', '--quiet', REPO_ROOT]
    # Only stdout, the image ID: a failed build's error stays on stderr for the log.
    image_id = subprocess.run(build, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()
    with DockerContainer(image_id).with_command('sleep infinity') as container:
        yield CoreContainer(container)

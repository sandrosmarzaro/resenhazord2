import asyncio
import os
import signal
from functools import partial

import anyio
import pytest

from bot.infrastructure.child_process import run_process

TIMEOUT_SECONDS = 30


class ChildFailedError(Exception):
    pass


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.fixture
def spawned(mocker):
    spawn = asyncio.create_subprocess_exec
    processes: list[asyncio.subprocess.Process] = []
    started = anyio.Event()

    async def spy(*args, **kwargs):
        process = await spawn(*args, **kwargs)
        processes.append(process)
        started.set()
        return process

    mocker.patch('bot.infrastructure.child_process.asyncio.create_subprocess_exec', side_effect=spy)
    return processes, started


class TestRun:
    @pytest.mark.anyio
    async def test_returns_the_output_of_the_child(self):
        output = await run_process(
            'sh',
            '-c',
            'echo out; echo err >&2',
            timeout_seconds=TIMEOUT_SECONDS,
            error=ChildFailedError,
        )

        assert output == (b'out\n', b'err\n')


class TestErrors:
    @pytest.mark.anyio
    async def test_raises_the_callers_error_with_what_the_child_printed(self):
        run = partial(
            run_process,
            'sh',
            '-c',
            'echo broken >&2; exit 3',
            timeout_seconds=TIMEOUT_SECONDS,
            error=ChildFailedError,
        )

        with pytest.raises(ChildFailedError, match='sh failed: broken'):
            await run()

    @pytest.mark.anyio
    async def test_raises_the_callers_error_when_the_child_prints_invalid_utf8(self):
        run = partial(
            run_process,
            'sh',
            '-c',
            r"printf '\377' >&2; exit 3",
            timeout_seconds=TIMEOUT_SECONDS,
            error=ChildFailedError,
        )

        with pytest.raises(ChildFailedError, match='sh failed: �'):
            await run()

    @pytest.mark.anyio
    async def test_kills_the_child_that_runs_past_the_timeout(self, spawned):
        processes, _ = spawned
        run = partial(run_process, 'sleep', '30', timeout_seconds=0.01, error=ChildFailedError)

        with pytest.raises(ChildFailedError, match='sleep timed out'):
            await run()
        assert processes[0].returncode == -signal.SIGKILL


class TestCancel:
    @pytest.mark.anyio
    async def test_kills_the_child_when_the_caller_is_cancelled(self, spawned):
        processes, started = spawned
        run = partial(
            run_process, 'sleep', '30', timeout_seconds=TIMEOUT_SECONDS, error=ChildFailedError
        )

        async with anyio.create_task_group() as group:
            group.start_soon(run)
            await started.wait()
            group.cancel_scope.cancel()

        assert processes[0].returncode == -signal.SIGKILL

    @pytest.mark.anyio
    async def test_kills_what_the_child_started(self, tmp_path):
        # yt-dlp runs ffmpeg as its own child. The script names its child's pid on a
        # fifo, which blocks until the test reads it.
        fifo = tmp_path / 'grandchild'
        os.mkfifo(fifo)
        run = partial(
            run_process,
            'sh',
            '-c',
            'sleep 30 & echo $! > "$0"; wait',
            str(fifo),
            timeout_seconds=TIMEOUT_SECONDS,
            error=ChildFailedError,
        )

        async with anyio.create_task_group() as group:
            group.start_soon(run)
            grandchild = os.pidfd_open(int(await anyio.Path(fifo).read_text()))
            group.cancel_scope.cancel()

        try:
            # A pidfd turns readable once its process exits.
            with anyio.fail_after(TIMEOUT_SECONDS / 10):
                await anyio.wait_readable(grandchild)
        finally:
            os.close(grandchild)

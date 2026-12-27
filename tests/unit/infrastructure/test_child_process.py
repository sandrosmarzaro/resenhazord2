import asyncio
import os
import signal
from functools import partial
from pathlib import Path

import anyio
import pytest

from bot.infrastructure.outside.child_process import run_process

TIMEOUT_SECONDS = 30
PID_BYTES = 32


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

    mocker.patch(
        'bot.infrastructure.outside.child_process.asyncio.create_subprocess_exec', side_effect=spy
    )
    return processes, started


@pytest.fixture
def fifo(tmp_path):
    # yt-dlp runs ffmpeg as its own child. The script names its child's pid on this
    # fifo, which blocks until the test reads it.
    path = tmp_path / 'grandchild'
    os.mkfifo(path)
    return path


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

    @pytest.mark.anyio
    async def test_kills_what_the_child_left_running_past_the_timeout(self, fifo):
        # The child exits at once, but what it started holds the output pipes open.
        run = partial(
            run_process,
            'sh',
            '-c',
            'sleep 30 & echo $! > "$0"',
            str(fifo),
            timeout_seconds=1,
            error=ChildFailedError,
        )

        async def times_out() -> None:
            with pytest.raises(ChildFailedError, match='sh timed out'):
                await run()

        async with anyio.create_task_group() as group:
            group.start_soon(times_out)
            grandchild = await _pidfd_named_on(fifo)

        await _exited(grandchild)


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
    async def test_kills_the_child_when_cancelled_while_it_spawns(self, spawned):
        # The child can start its own before the spawn returns, and CPython's cleanup
        # of an interrupted spawn kills the child alone.
        processes, _ = spawned
        run = partial(
            run_process, 'sleep', '30', timeout_seconds=TIMEOUT_SECONDS, error=ChildFailedError
        )

        async with anyio.create_task_group() as group:
            group.start_soon(run)
            group.cancel_scope.cancel()

        assert [process.returncode for process in processes] == [-signal.SIGKILL]

    @pytest.mark.anyio
    async def test_kills_what_the_child_started(self, fifo):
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
            grandchild = await _pidfd_named_on(fifo)
            group.cancel_scope.cancel()

        await _exited(grandchild)


async def _pidfd_named_on(fifo: Path) -> int:
    # Opened for writing too, so the open does not wait for the shell and the wait for
    # its pid stays bounded and cancellable.
    descriptor = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    try:
        with anyio.fail_after(TIMEOUT_SECONDS / 10):
            await anyio.wait_readable(descriptor)
        return os.pidfd_open(int(os.read(descriptor, PID_BYTES)))
    finally:
        os.close(descriptor)


async def _exited(pidfd: int) -> None:
    try:
        # A pidfd turns readable once its process exits.
        with anyio.fail_after(TIMEOUT_SECONDS / 10):
            await anyio.wait_readable(pidfd)
    finally:
        os.close(pidfd)

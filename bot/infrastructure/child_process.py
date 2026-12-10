import asyncio
import contextlib
import os
import signal
from collections.abc import Callable

import anyio


async def run_process(
    *args: str, timeout_seconds: float, error: Callable[[str], Exception]
) -> tuple[bytes, bytes]:
    # A cancelled communicate() leaves the child running on files its caller then
    # removes (#480): kill it on timeout and on cancel alike, and reap it. Its own
    # session puts what it starts (yt-dlp's ffmpeg) in the group the kill reaches.
    program = args[0]
    # Shielded: the child can start its own before the spawn returns, and CPython's
    # cleanup of an interrupted spawn kills the child alone.
    with anyio.CancelScope(shield=True):
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
    try:
        with anyio.fail_after(timeout_seconds):
            output, errors = await process.communicate()
    except TimeoutError as timed_out:
        await _kill_group(process)
        msg = f'{program} timed out'
        raise error(msg) from timed_out
    except BaseException:
        await _kill_group(process)
        raise
    if process.returncode != 0:
        msg = f'{program} failed: {errors.decode(errors="replace").strip()}'
        raise error(msg)
    return output, errors


async def _kill_group(process: asyncio.subprocess.Process) -> None:
    # The child may have exited already while what it started holds the pipes open,
    # and the group is gone once all of them have.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    with anyio.CancelScope(shield=True):
        await process.wait()

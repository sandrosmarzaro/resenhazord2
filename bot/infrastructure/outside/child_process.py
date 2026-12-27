import asyncio
import contextlib
import os
import signal
from collections.abc import Callable

import anyio


async def run_process(
    *args: str, timeout_seconds: float, error: Callable[[str], Exception]
) -> tuple[bytes, bytes]:
    # Its own session, so a kill on timeout or cancel reaches yt-dlp's ffmpeg (#480).
    program = args[0]
    # Shielded: an interrupted spawn would kill the child and leave what it started.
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
    # The group is gone once all that it started has exited.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    with anyio.CancelScope(shield=True):
        await process.wait()

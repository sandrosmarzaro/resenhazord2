import asyncio
from collections.abc import Callable

import anyio


async def run_process(
    *args: str, timeout_seconds: float, error: Callable[[str], Exception]
) -> tuple[bytes, bytes]:
    # A cancelled communicate() leaves the child running on files its caller then
    # removes (#480): kill it on timeout and on cancel alike, and reap it.
    program = args[0]
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        with anyio.fail_after(timeout_seconds):
            output, errors = await process.communicate()
    except TimeoutError as timed_out:
        msg = f'{program} timed out'
        raise error(msg) from timed_out
    finally:
        if process.returncode is None:
            process.kill()
            with anyio.CancelScope(shield=True):
                await process.wait()
    if process.returncode != 0:
        msg = f'{program} failed: {errors.decode(errors="replace").strip()}'
        raise error(msg)
    return output, errors

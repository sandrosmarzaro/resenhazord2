"""Send the dead-lettered commands back to the quorum commands queue.

Runs inside the core bot container, which reaches the edge broker:

    uv run task dlq:replay
"""

import asyncio

from bot.infrastructure.dead_letters import DeadLetters
from bot.settings import Settings


def main(rabbitmq_url: str) -> None:
    dead_letters = DeadLetters(rabbitmq_url)
    listed = asyncio.run(dead_letters.preview())
    for letter in listed:
        print(f'{letter.id}  {letter.chat}  {letter.text!r}')
    if not listed:
        print('The DLQ is empty.')
        return
    if input('Replay every command in the DLQ? [y/N] ').strip().lower() != 'y':
        return
    replayed = asyncio.run(dead_letters.replay())
    print(f'Replayed {replayed} commands.')


if __name__ == '__main__':
    main(Settings().rabbitmq_url)

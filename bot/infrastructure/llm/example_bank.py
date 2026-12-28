from collections.abc import Sequence
from typing import ClassVar

from bot.data.agent.agent_examples import AGENT_EXAMPLES
from bot.domain.commands.base import Command
from bot.domain.models.agent.retrieved_example import RetrievedExample
from bot.domain.models.command.config import CommandScope
from bot.domain.shared.command_registry import CommandRegistry


class _BankBuilder:
    EXCLUDED_SCOPES: ClassVar[frozenset[CommandScope]] = frozenset(
        {CommandScope.NSFW, CommandScope.INTERNAL, CommandScope.DISABLED}
    )

    @classmethod
    def is_included(cls, command: Command) -> bool:
        config = command.config
        return not config.private and config.scope not in cls.EXCLUDED_SCOPES

    @classmethod
    def baseline_for(cls, command: Command) -> list[RetrievedExample]:
        config = command.config
        target = f',{config.name}'
        phrasings = [config.name, *config.aliases]
        if command.menu_description:
            phrasings.append(command.menu_description)
        return [RetrievedExample(text=phrasing, command=target) for phrasing in phrasings]


def build_example_bank(
    registry: CommandRegistry,
    hand_examples: list[tuple[str, str]] | None = None,
    approved: Sequence[RetrievedExample] = (),
) -> list[RetrievedExample]:
    """Merge the approved and hand-authored examples with a generated per-command baseline.

    The first of two with the same text wins: what the owner approved, then a curated
    phrasing, then the baseline.
    """
    examples = AGENT_EXAMPLES if hand_examples is None else hand_examples

    bank: list[RetrievedExample] = []
    seen: set[str] = set()

    for example in approved:
        _dedup_add(bank, seen, example)

    for text, target in examples:
        _dedup_add(bank, seen, RetrievedExample(text=text, command=target))

    for command in registry.commands:
        if not _BankBuilder.is_included(command):
            continue
        for example in _BankBuilder.baseline_for(command):
            _dedup_add(bank, seen, example)

    return bank


def _dedup_add(bank: list[RetrievedExample], seen: set[str], example: RetrievedExample) -> None:
    key = example.text.strip().lower()
    if key in seen:
        return
    seen.add(key)
    bank.append(example)

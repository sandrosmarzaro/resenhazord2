from collections.abc import Iterable

from bot.domain.shared.command_registry import CommandRegistry


def recalls(registry: CommandRegistry, example_commands: Iterable[str], command: str) -> bool:
    """Whether an example leads to the command. Both go by aliases, so the bot routes them."""
    target = registry.get_strategy(command)
    return target is not None and any(
        registry.get_strategy(example) is target for example in example_commands
    )

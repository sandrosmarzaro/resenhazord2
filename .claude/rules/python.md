# Python rules

**Scope**: `*.py`

Things that lint, format, or typecheck cannot catch. Follow PEP 8 plus the below.

## Structure

- **Early returns** — flatten with guard clauses. Avoid nested `if`/`elif`/`else`.
  Two-branch `if`/`else` is fine; three or more branches → dict dispatch.
- **Dict dispatch over `elif` chains** — when selecting behavior on a value (file
  extension, content type, command key), use a dict lookup, not `elif`.
- **Polymorphism over isinstance chains** — `to_dict()`, `__str__()`, `render()`
  methods on data classes. Keep serialization next to the data it describes.
- **No `__init__.py`** — Python 3.3+ uses namespace packages (PEP 420); they are useless.

## Design patterns: the language first

Many Gang of Four patterns are workarounds for features Python already has
([python-patterns.guide](https://python-patterns.guide/),
[Are Design Patterns Missing Language Features](https://wiki.c2.com/?AreDesignPatternsMissingLanguageFeatures)).
Before writing a pattern's classes, use the feature:

| Instead of | Write |
|---|---|
| Strategy, Command, a class with one method | a function, a `Callable` parameter, `functools.partial` |
| Abstract Factory, Factory Method, Prototype | pass the class or a callable (`parse_float=Decimal`); a dict of classes or `partial`s |
| Builder | keyword arguments with defaults; `dataclasses.replace` for a changed copy |
| Singleton (`__new__`, `_instance`, `get_instance`) | one instance built in the composition root (`bot/composition/`) and injected |
| Visitor, `isinstance` switches | a method on each type, or `functools.singledispatch` |
| Iterator | a generator, or `__iter__` |
| Observer | a list of callables |
| Facade, a class of only `@staticmethod`/`@classmethod` | a module of functions |
| Flyweight, a hand-rolled cache | `functools.cache`, `dict.setdefault` |
| Template Method (subclass to vary a step) | pass the step as a callable |
| a magic return value (`-1`, `''`) | `None`, or a private `object()` sentinel compared with `is` |

Still worth their classes, kept small: Adapter (the ports and adapters this repo is built
on), Composite (the same method on each type, duck-typed, no `isinstance`), the Decorator
pattern for wrapping an object you can't change (unrelated to the `@decorator` syntax), and a state
machine whose states carry data.

- **Composition over inheritance.** Inherit only from a port (`typing.Protocol`) or a base
  class a framework requires. No mixins, no multiple inheritance of behavior, no classes
  built with `type()`.
- **A method that never reads `self` is a function.** In new code a class with no instance
  state is a module. Existing classes change only when touched for another reason.
- **No `if`/`isinstance` to make types look alike.** If symmetry needs a type check, the
  types aren't symmetric. Give each its own method or drop the shared interface.
- **No I/O at import time**, and none in the constructor of an object built at import time.
  Defer it to the first call or to the app's lifespan.

### CUPID as the review lens

[CUPID](https://dannorth.net/blog/cupid-for-joyful-coding/) names properties to move
toward. Code sits closer to them or further away, with no pass or fail. Ask of each
change:

- **Composable**: small surface, intention-revealing names, few dependencies.
- **Unix philosophy**: does one thing well, judged by its purpose from the outside. Code
  that changes together stays together; don't split it into layers only to satisfy SRP.
- **Predictable**: same input, same behavior; easy to test; observable (logs, metrics,
  spans).
- **Idiomatic**: Pythonic first (`import this`), then the local idioms in these rules.
- **Domain-based**: names and module layout come from the domain (for example
  `bot/domain/services/market_map/`), and framework artifacts don't set the layout.

When a size limit or SOLID reading in CLAUDE.md pulls against these, keep the code that
changes together in one place and say why in the PR.

## Imports

- **No `if TYPE_CHECKING:` blocks.** PEP 649 (3.14+) already defers annotation
  evaluation, so a type-only import is a plain import (ruff TC001–TC003 are off for
  this reason). When the import is heavy or closes a cycle, use the 3.15 `lazy`
  keyword (PEP 810) instead: `lazy from bot.domain.commands.base import Command  # type: ignore[syntax]`.
  The module loads on first use of the name. Keep the bare `# type: ignore[syntax]`
  until zuban parses `lazy`.
- **A lazy name used at import time resolves at once**: class bases, decorators,
  default values, module-level calls. `lazy` does not break a cycle there; move the
  use into a function or restructure.

## Constants and data

- **No magic numbers** — every numeric literal has a named constant. HTTP status
  comparisons use `from http import HTTPStatus`, never `== 200`.
- **`ClassVar[dict[...]]` for class-scoped mutable constants** — avoid bare
  module-level dicts or lists.
- **No bare module-level `FOO = ...`** in command / service / adapter / handler
  files. Only exception: `logger = structlog.get_logger()`.
- **Lookup tables live in `bot/data/`** — dicts, lists, sets, enum maps, emoji
  tables, even small ones. Named exports only. No inline data in command files.

## Broker idempotency

- **At-least-once delivery means commands can be redelivered** after a crash gap
  ([ADR 0001](../../docs/adr/0001-at-least-once-delivery.md)). Most commands are
  replay-safe (pure render, `$addToSet`/`$pull`, idempotent WhatsApp writes).
- **Any new non-idempotent command** (economy, points, counters — anything
  money- or state-meaningful) must either be made replay-safe or gate on the
  `CommandData.message_id` idempotency key (a short-TTL Redis `SET` inbox). Don't
  add a `$inc`-style counter without one: use `IdempotentCounter`
  (`bot/infrastructure/mongo/idempotent_counter.py`), keyed by `message_id` or another
  natural key, as `,borges` and the steal-group colony counter do.

## Logging

- Always `structlog.get_logger()` at module top — never `logging.getLogger`.
- No `print` in runtime code.

## Suppression

- **No `# noqa`, `# type: ignore`, `# fmt: off`** without written justification in
  the line above. Ask before adding a new suppression. Only acceptable without
  approval: `# noqa: S311` for non-crypto `random` usage.

## Naming

- **English for file names, class names, functions, variables.** User-facing
  trigger strings (`CommandConfig.name`, `aliases`), reply text, and
  `menu_description` stay pt-br — that is product voice, not code naming.
- **No abbreviations** — `resp` → `response`, `msg` → `message`, `cfg` →
  `config`. Loop counters (`i`, `j`) are the only single-letter vars.
- Proper-noun acronyms (FIPE, IBGE, CNPJ) keep their casing.

## Size limits

See CLAUDE.md Code Philosophy for the canonical numbers (≤ 3 public methods / ≤ 7
attributes / ≤ 150 LOC per class, ≤ 4 params per function).

## Architecture gate

`uv run task architecture` fails when `bot/` breaks one of these. The numbers live at the top of
`scripts/architecture.py`.

- A file has at most 200 lines, a class 150 lines and 3 public methods. Properties and
  constructors (a classmethod that returns the class) aren't counted. Tables in `bot/data/`
  have no size limit.
- A file has at most 7 constants, and a constant with the same name and value appears in at most
  2 files. An `Enum` is not counted.
- A folder has at most 12 modules, and at most 3 when it also has subfolders.
- A comment takes one line, only where someone would break something without it. A longer reason goes
  to [docs/pitfalls.md](../../docs/pitfalls.md), and a decision to an ADR.
- `domain`, `ports` and `data` import nothing from `application`, `infrastructure` or `adapters`.
  `application` imports nothing from `infrastructure` or `adapters`, and `infrastructure` nothing
  from `application` or `adapters`.

What already broke a rule is in `scripts/architecture.json`. That debt only shrinks: a new
violation fails, and a smaller one has to be recorded with `uv run task architecture:update`,
which refuses to grow the total. Never raise a number in that file by hand.

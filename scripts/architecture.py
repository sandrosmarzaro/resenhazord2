"""Check the size, the folders and the import direction of the code against a shrinking debt."""

import ast
import io
import json
import re
import sys
import tokenize
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cached_property
from itertools import pairwise
from pathlib import Path

type Findings = dict[str, int]

ROOT = Path(__file__).parent.parent
DEBT = Path(__file__).with_suffix('.json')
FILE_LINES = 200
CLASS_LINES = 150
PUBLIC_METHODS = 3
CONSTANTS = 7
FOLDER_MODULES = 12
LOOSE_MODULES = 3
COMMENT_LINES = 1
REPEATED_CONSTANT = 2
FORBIDDEN = frozendict(
    {
        'data': {'adapters', 'application', 'infrastructure'},
        'domain': {'adapters', 'application', 'infrastructure'},
        'ports': {'adapters', 'application', 'infrastructure'},
        'application': {'adapters', 'infrastructure'},
        'infrastructure': {'adapters', 'application'},
    }
)
CONSTANT_NAME = re.compile(r'_?[A-Z][A-Z0-9_]+')
SUPPRESSION = re.compile(r'#\s*(noqa|type:|fmt:|pragma|nosec)')
PROPERTIES = frozenset({'property', 'cached_property', 'setter'})
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Module:
    name: str
    text: str

    @property
    def layer(self) -> str:
        _, *folders, _ = Path(self.name).parts
        return folders[0] if folders else ''

    @cached_property
    def tree(self) -> ast.Module:
        return ast.parse(self.text)

    @cached_property
    def classes(self) -> list[ast.ClassDef]:
        return [node for node in ast.walk(self.tree) if isinstance(node, ast.ClassDef)]

    @cached_property
    def constants(self) -> list[tuple[str, str]]:
        scopes = [self.tree, *(node for node in self.classes if not _is_enum(node))]
        return [pair for scope in scopes for pair in _constants(scope)]

    @cached_property
    def comment_blocks(self) -> Iterator[int]:
        tokens = tokenize.generate_tokens(io.StringIO(self.text).readline)
        rows = [
            token.start[0]
            for token in tokens
            if token.type == tokenize.COMMENT
            and token.line.lstrip().startswith('#')
            and not SUPPRESSION.match(token.string)
        ]
        length = 1
        for row, following in pairwise([*rows, -1]):
            if following == row + 1:
                length += 1
                continue
            yield length
            length = 1


def _is_enum(node: ast.ClassDef) -> bool:
    return any(ast.unparse(base).endswith(('Enum', 'Flag')) for base in node.bases)


def _constants(scope: ast.Module | ast.ClassDef) -> Iterator[tuple[str, str]]:
    for node in scope.body:
        if not isinstance(node, ast.Assign | ast.AnnAssign) or node.value is None:
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if isinstance(target, ast.Name) and CONSTANT_NAME.fullmatch(target.id):
                yield target.id.lstrip('_'), ast.unparse(node.value)


def read(root: Path) -> list[Module]:
    return [
        Module(path.relative_to(root).as_posix(), path.read_text())
        for path in sorted((root / 'bot').rglob('*.py'))
    ]


def file_lines(modules: list[Module]) -> Findings:
    sizes = {module.name: len(module.text.splitlines()) for module in _code(modules)}
    return _over(sizes, FILE_LINES)


def class_lines(modules: list[Module]) -> Findings:
    sizes = {
        f'{module.name}:{node.name}': (node.end_lineno or 0) - node.lineno + 1
        for module in _code(modules)
        for node in module.classes
    }
    return _over(sizes, CLASS_LINES)


def public_methods(modules: list[Module]) -> Findings:
    sizes = {
        f'{module.name}:{node.name}': sum(_is_behavior(item, node) for item in node.body)
        for module in modules
        for node in module.classes
    }
    return _over(sizes, PUBLIC_METHODS)


def _is_behavior(item: ast.stmt, owner: ast.ClassDef) -> bool:
    """A public method. A property is data, and a constructor makes the object."""
    if not isinstance(item, FUNCTIONS) or item.name.startswith('_'):
        return False
    decorators = {ast.unparse(one).rpartition('.')[2] for one in item.decorator_list}
    if decorators & PROPERTIES:
        return False
    returned = ast.walk(item.returns) if item.returns else ()
    makes_one = any(isinstance(n, ast.Name) and n.id in {owner.name, 'Self'} for n in returned)
    return not ('classmethod' in decorators and makes_one)


def constants(modules: list[Module]) -> Findings:
    return _over({module.name: len(module.constants) for module in _code(modules)}, CONSTANTS)


def repeated_constants(modules: list[Module]) -> Findings:
    pairs = Counter(pair for module in modules for pair in set(module.constants))
    return _over({f'{name} = {value}': n for (name, value), n in pairs.items()}, REPEATED_CONSTANT)


def comment_blocks(modules: list[Module]) -> Findings:
    sizes = {module.name: max(module.comment_blocks, default=0) for module in modules}
    return _over(sizes, COMMENT_LINES)


def folder_modules(modules: list[Module]) -> Findings:
    return _over(_folders(modules), FOLDER_MODULES)


def loose_modules(modules: list[Module]) -> Findings:
    folders = _folders(modules)
    parents = {str(parent) for folder in folders for parent in Path(folder).parents}
    return _over({folder: n for folder, n in folders.items() if folder in parents}, LOOSE_MODULES)


def forbidden_imports(modules: list[Module]) -> Findings:
    counts = {
        module.name: sum(
            layer in FORBIDDEN.get(module.layer, ()) for layer in _imported_layers(module)
        )
        for module in modules
    }
    return _over(counts, 0)


def _imported_layers(module: Module) -> Iterator[str]:
    for node in ast.walk(module.tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        source = f'{node.module}.' if isinstance(node, ast.ImportFrom) else ''
        targets = {source + alias.name for alias in node.names}
        yield from {name.split('.')[1] for name in targets if name.startswith('bot.')}


def _code(modules: list[Module]) -> list[Module]:
    return [module for module in modules if module.layer != 'data']


def _folders(modules: list[Module]) -> Findings:
    return Counter(str(Path(module.name).parent) for module in modules)


def _over(sizes: Findings, limit: int) -> Findings:
    return {name: size for name, size in sorted(sizes.items()) if size > limit}


RULES: frozendict[str, Callable[[list[Module]], Findings]] = frozendict(
    {
        rule.__name__: rule
        for rule in (
            file_lines,
            class_lines,
            public_methods,
            constants,
            repeated_constants,
            comment_blocks,
            folder_modules,
            loose_modules,
            forbidden_imports,
        )
    }
)


def measure(root: Path) -> dict[str, Findings]:
    modules = read(root)
    return {name: rule(modules) for name, rule in RULES.items()}


def problems(found: dict[str, Findings], debt: dict[str, Findings]) -> list[str]:
    return [
        f'{rule}: {name} is {size}, was {debt[rule].get(name, "inside the limit")}'
        for rule, sizes in found.items()
        for name, size in sizes.items()
        if size > debt[rule].get(name, 0)
    ]


def grown(found: dict[str, Findings], debt: dict[str, Findings]) -> list[str]:
    return [
        f'{rule}: {len(sizes)} places adding up to {sum(sizes.values())}, '
        f'was {len(debt[rule])} adding up to {sum(debt[rule].values())}'
        for rule, sizes in found.items()
        if len(sizes) > len(debt[rule]) or sum(sizes.values()) > sum(debt[rule].values())
    ]


def main(arguments: list[str], root: Path = ROOT, file: Path = DEBT) -> int:
    found, debt = measure(root), json.loads(file.read_text())
    update = arguments == ['--update']
    complaints = grown(found, debt) if update else problems(found, debt)
    if complaints:
        sys.stdout.write('\n'.join(complaints) + '\n')
        return 1
    if update:
        file.write_text(json.dumps(found, indent=2, ensure_ascii=False) + '\n')
    elif found != debt:
        sys.stdout.write('The debt shrank. Record it with: uv run task architecture:update' + '\n')
        return 1
    sys.stdout.write(', '.join(f'{rule} {len(sizes)}' for rule, sizes in found.items()) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

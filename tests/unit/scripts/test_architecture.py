import json

import pytest

from scripts.architecture import RULES, main, measure

CLEAN = {rule: {} for rule in RULES}


@pytest.fixture
def repo(tmp_path):
    def write(files):
        for name, text in files.items():
            path = tmp_path / 'bot' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return tmp_path

    return write


@pytest.fixture
def debt(tmp_path):
    file = tmp_path / 'debt.json'
    file.write_text(json.dumps(CLEAN))
    return file


def lines(count):
    return '\n'.join(f'a{i} = {i}' for i in range(count))


class TestRules:
    @pytest.mark.parametrize(
        ('rule', 'files', 'expected'),
        [
            ('file_lines', {'domain/a.py': lines(201)}, {'bot/domain/a.py': 201}),
            (
                'class_lines',
                {'domain/a.py': 'class Big:\n' + '    x = 1\n' * 150},
                {'bot/domain/a.py:Big': 151},
            ),
            (
                'public_methods',
                {
                    'domain/a.py': 'class Wide:\n    def _own(self): ...\n'
                    + ''.join(f'    async def m{i}(self): ...\n' for i in range(4))
                },
                {'bot/domain/a.py:Wide': 4},
            ),
            (
                'public_methods',
                {
                    'domain/a.py': (
                        'class Wide:\n'
                        '    @property\n    def size(self) -> int: ...\n'
                        '    @size.setter\n    def size(self, size: int) -> None: ...\n'
                        '    @classmethod\n    def of(cls) -> Wide | None: ...\n'
                        '    @classmethod\n    def new(cls) -> Self: ...\n'
                        '    @classmethod\n    def every(cls) -> list[Self]: ...\n'
                    )
                    + ''.join(f'    def m{i}(self) -> Wide: ...\n' for i in range(3))
                },
                {'bot/domain/a.py:Wide': 4},
            ),
            (
                'constants',
                {'domain/a.py': ''.join(f'NAME_{i}: int = {i}\n' for i in range(8))},
                {'bot/domain/a.py': 8},
            ),
            (
                'repeated_constants',
                {
                    'domain/a.py': "TABLE = 'x'",
                    'domain/b.py': "_TABLE = 'x'",
                    'ports/c.py': "class C:\n    TABLE = 'x'",
                },
                {"TABLE = 'x'": 3},
            ),
            (
                'comment_blocks',
                {'domain/a.py': '# one\na = 1\n# two\n# lines\n'},
                {'bot/domain/a.py': 2},
            ),
            (
                'folder_modules',
                {f'domain/m{i}.py': '' for i in range(13)},
                {'bot/domain': 13},
            ),
            (
                'loose_modules',
                {'domain/sub/a.py': ''} | {f'domain/m{i}.py': '' for i in range(4)},
                {'bot/domain': 4},
            ),
            (
                'forbidden_imports',
                {
                    'domain/a.py': 'from bot.infrastructure.x import y, z\n'
                    'import bot.adapters.z\nfrom bot import application'
                },
                {'bot/domain/a.py': 3},
            ),
        ],
    )
    def test_reports_only_the_broken_rule(self, repo, rule, files, expected):
        assert measure(repo(files)) == CLEAN | {rule: expected}

    @pytest.mark.parametrize(
        'files',
        [
            {'data/table.py': lines(300)},
            {
                'domain/kind.py': 'class K(StrEnum):\n'
                + ''.join(f'    K{i} = {i}\n' for i in range(9))
            },
            {'domain/a.py': '# why\n# noqa: X\n# type: ignore\nNAME: int\n'},
            {'adapters/a.py': 'from bot.infrastructure.x import y'},
            {'main.py': 'from bot.adapters.http.app import app\nimport os'},
        ],
    )
    def test_accepts_what_is_allowed(self, repo, files):
        assert measure(repo(files)) == CLEAN


class TestDebt:
    def test_a_clean_tree_passes(self, repo, debt):
        assert main([], repo({'domain/a.py': ''}), debt) == 0

    def test_a_new_violation_fails_and_says_where(self, repo, debt, capsys):
        root = repo({'domain/a.py': lines(201)})

        assert main([], root, debt) == 1
        assert capsys.readouterr().out == (
            'file_lines: bot/domain/a.py is 201, was inside the limit\n'
        )

    def test_a_violation_that_shrank_has_to_be_recorded(self, repo, debt):
        root = repo({'domain/a.py': lines(201)})
        debt.write_text(json.dumps(CLEAN | {'file_lines': {'bot/domain/a.py': 250}}))

        assert main([], root, debt) == 1
        assert main(['--update'], root, debt) == 0
        assert json.loads(debt.read_text())['file_lines'] == {'bot/domain/a.py': 201}
        assert main([], root, debt) == 0

    def test_a_moved_file_keeps_its_debt(self, repo, debt):
        debt.write_text(json.dumps(CLEAN | {'file_lines': {'bot/domain/old.py': 201}}))

        assert main(['--update'], repo({'domain/new.py': lines(201)}), debt) == 0

    def test_an_update_never_grows_the_debt(self, repo, debt):
        before = debt.read_text()

        assert main(['--update'], repo({'domain/a.py': lines(201)}), debt) == 1
        assert debt.read_text() == before

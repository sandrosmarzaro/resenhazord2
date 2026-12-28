import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    ('module', 'dependency'),
    [
        ('bot.domain.commands.fun.lottery', 'bs4'),
        ('bot.domain.commands.adult.porno', 'bs4'),
        ('bot.domain.services.adult.rule34_images', 'bs4'),
        ('bot.domain.services.football.full_lineup_builder', 'statistics'),
        ('bot.domain.services.football.team_name_matcher', 'difflib'),
        ('bot.infrastructure.outside.http_session', 'httpx_retries'),
    ],
)
def test_importing_a_module_defers_its_heavy_dependency(module, dependency):
    probe = f'import sys, {module}; sys.exit({dependency!r} in sys.modules)'

    result = subprocess.run([sys.executable, '-c', probe], check=False)

    assert result.returncode == 0

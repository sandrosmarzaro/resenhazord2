import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestPitfalls:
    def test_every_file_it_explains_exists(self):
        named = re.findall(r'^- `([^`]+)`', (ROOT / 'docs/pitfalls.md').read_text(), re.MULTILINE)

        missing = [name for name in named if not (ROOT / name).is_file()]

        assert named
        assert missing == []

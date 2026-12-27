import ast
import re
from contextlib import suppress


def parse_opgg_text(text: str) -> dict:
    """Reads `class Name: field, field` lines and the one `Name(...)` value after them."""
    fields = {
        name.lower(): [field.strip() for field in names.split(',')]
        for name, names in re.findall(r'^class (\w+): (.+)', text, re.MULTILINE)
    }
    before, _, value = text.strip().partition('(')
    if not before or not value.endswith(')'):
        return {}
    root = before.split()[-1].lower()
    return {root: _parse_nested(value[:-1], fields, root)}


def _parse_nested(data_str: str, field_mapping: dict[str, list[str]], context: str) -> dict:
    fields = field_mapping.get(context, [])
    args = _split_args(data_str)
    result = {}

    for idx, raw_arg in enumerate(args):
        field_name = fields[idx] if idx < len(fields) else f'field_{idx}'
        result[field_name] = _parse_arg(raw_arg, field_mapping)

    return result


def _split_args(data_str: str) -> list[str]:
    args = []
    depth = start = 0
    # What is inside quotes separates nothing, so it is blanked out at the same length.
    unquoted = re.sub(r'(?<!\w)(["\']).*?\1(?!\w)', lambda quoted: '_' * len(quoted[0]), data_str)
    for index, char in enumerate(unquoted):
        depth += (char in '([') - (char in ')]')
        if char == ',' and depth == 0:
            args.append(data_str[start:index].strip())
            start = index + 1
    return [*args, data_str[start:].strip()]


def _parse_arg(arg: str, field_mapping: dict[str, list[str]]) -> dict | list | str | int | float:
    if arg.startswith('[') and arg.endswith(']'):
        return _parse_list(arg)
    if nested := re.fullmatch(r'(\w+)\((.*)\)', arg):
        return _parse_nested(nested[2], field_mapping, nested[1].lower())
    return _parse_value(arg)


def _parse_list(text: str) -> list:
    try:
        return ast.literal_eval(text)
    except Exception:  # noqa: BLE001
        return [text]


def _parse_value(text: str) -> str | int | float:
    for number in (int, float):
        with suppress(ValueError):
            return number(text)
    return text[1:-1] if text[:1] in {'"', "'"} and text[-1] == text[0] else text

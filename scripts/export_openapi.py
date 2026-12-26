"""Print the API's OpenAPI schema, which web/ generates its types from."""

import json

from bot.adapters.http.app import app


def render() -> str:
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + '\n'


if __name__ == '__main__':
    print(render(), end='')

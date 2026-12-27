from typing import Annotated

from fastapi import Header, Request


def visitor_address(
    request: Request,
    cf_connecting_ip: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> str:
    # Behind the tunnel every connection comes from cloudflared, and Cloudflare names the
    # visitor. It overwrites the header, so a visitor can't pick another address.
    return cf_connecting_ip or (request.client.host if request.client else '')


def visitor_country(
    cf_ipcountry: Annotated[str | None, Header(include_in_schema=False)] = None,
) -> str:
    # XX is unknown, and T1 is Tor.
    code = cf_ipcountry or ''
    return code if code.isalpha() and code != 'XX' else ''

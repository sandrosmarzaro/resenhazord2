from ipaddress import IPv6Address, ip_address, ip_network

# One person holds a whole /64 of addresses.
IPV6_PREFIX = 64


def visitor_of(address: str) -> str:
    """Who is behind a network address: itself, or its network when it is IPv6."""
    if not isinstance(ip_address(address), IPv6Address):
        return address
    return str(ip_network((address, IPV6_PREFIX), strict=False))

import socket
from urllib.parse import urlsplit

LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


def lan_addresses() -> list[str]:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            address = probe.getsockname()[0]
    except OSError:
        return ["127.0.0.1"]
    return [address] if address and not address.startswith("0.") else ["127.0.0.1"]


def is_local(host: str | None) -> bool:
    return host in LOCAL_HOSTS


def is_same_origin(origin: str | None, host: str | None) -> bool:
    if origin is None:
        return True
    return host is not None and urlsplit(origin).netloc == host


def is_teacher(client_host: str | None, origin: str | None, host: str | None) -> bool:
    return is_local(client_host) and is_same_origin(origin, host)

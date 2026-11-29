"""Shared, side-effect-free resident Core endpoint configuration."""
import os
import socket
from urllib.parse import urlsplit


def core_url():
    return (os.getenv("LUMEN_CORE_URL") or
            f"http://127.0.0.1:{os.getenv('LUMEN_PORT', '8090')}").rstrip("/")


def local_bind(url):
    """Return bind host and port, or refuse inconsistent/remote launch settings."""
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise ValueError("El supervisor solo inicia un Core HTTP local. Comprueba LUMEN_CORE_URL.")
    port = parsed.port or 80
    configured = os.getenv("LUMEN_PORT")
    if configured and int(configured) != port:
        raise ValueError("LUMEN_PORT y LUMEN_CORE_URL no coinciden; configura ambos al mismo puerto.")
    if not 1 <= port <= 65535:
        raise ValueError("Puerto Core inválido.")
    return os.getenv("LUMEN_HOST", "127.0.0.1"), port


def port_is_listening(url):
    parsed = urlsplit(url)
    if parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        return False
    try:
        with socket.create_connection((parsed.hostname, parsed.port or 80), timeout=.5):
            return True
    except OSError:
        return False


def is_gaia_health(payload):
    expected = os.getenv("LUMEN_ASSISTANT_NAME", "GAIA").strip() or "GAIA"
    return (isinstance(payload, dict)
            and str(payload.get("name", "")).casefold() == expected.casefold()
            and bool(payload.get("version"))
            and str(payload.get("status", "")).lower() in {"online", "ok", "healthy"})

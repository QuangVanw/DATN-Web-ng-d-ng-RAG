import hashlib
import hmac
import os
import re
import ssl
from pathlib import Path
from urllib.parse import unquote, urlsplit

from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


class PinnedMySQLContext(ssl.SSLContext):
    """Check the SSH-provisioned leaf certificate before PyMySQL sends credentials."""

    def wrap_socket(self, *args, **kwargs):
        sock = super().wrap_socket(*args, **kwargs)
        try:
            digest = hashlib.sha256(sock.getpeercert(binary_form=True)).digest()
            if not hmac.compare_digest(digest, self.expected_digest):
                raise ssl.SSLCertVerificationError("MySQL certificate fingerprint mismatch")
        except Exception:
            sock.close()
            raise
        return sock


def mysql_tls_context(ca, pem, fingerprint):
    if fingerprint:
        if not (ca or pem) or not re.fullmatch(r"[a-fA-F0-9]{64}", fingerprint):
            raise ValueError("Missing CA or invalid SHA-256 fingerprint")
        ctx = PinnedMySQLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cafile=ca, cadata=pem)
        ctx.expected_digest = bytes.fromhex(fingerprint)
        # MySQL's generated certificate does not name the Railway TCP proxy.
        # Require both a valid private CA chain and the exact server certificate.
        ctx.check_hostname = False
    else:
        ctx = ssl.create_default_context(cafile=ca, cadata=pem)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def cloud_settings(values):
    """Read either a resolved public URL or a complete set of public TCP settings."""
    url = values.get("MYSQL_PUBLIC_URL")
    try:
        if url:
            parsed = urlsplit(url)
            if parsed.scheme != "mysql" or parsed.fragment or "${" in url:
                raise ValueError
            host, port = parsed.hostname, parsed.port
            user = unquote(parsed.username or "")
            password = unquote(parsed.password or "")
            database = unquote(parsed.path[1:])
        else:
            host = values.get("MYSQL_HOST")
            port = int(values.get("MYSQL_PORT") or 0)
            user = values.get("MYSQL_USER")
            password = values.get("MYSQL_PASSWORD")
            database = values.get("MYSQL_DATABASE")
        if not all((host, port, user, password, database)) or not 0 < port < 65536:
            raise ValueError
        if (host.lower().endswith(".internal") or host.lower() in ("localhost", "127.0.0.1", "::1")
                or any(char in host for char in ":/ @${}") or "/" in database):
            raise ValueError
    except ValueError:
        raise RuntimeError("Invalid or incomplete Railway public connection settings") from None

    try:
        ca = values.get("MYSQL_SSL_CA") or None
        pem = values.get("MYSQL_SSL_CA_PEM") or None
        ctx = mysql_tls_context(ca, pem, values.get("MYSQL_SSL_CERT_SHA256"))
    except (ValueError, OSError):
        raise RuntimeError("Invalid MySQL CA certificate") from None
    return dict(MYSQL_HOST=host, MYSQL_PORT=port, MYSQL_USER=user,
                MYSQL_PASSWORD=password, MYSQL_DATABASE=database, MYSQL_TLS={"ssl": ctx})


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    TEMPLATES_AUTO_RELOAD = os.getenv("VERCEL") != "1"
    MAX_UPLOAD_FILES = 10
    MAX_CONTENT_LENGTH = 128 * 1024
    MAX_FORM_PARTS = 32
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("VERCEL") == "1"
    CLOUD = SESSION_COOKIE_SECURE or bool(os.getenv("MYSQL_PUBLIC_URL")) or os.getenv("SMARTDOC_ENV") == "cloud"
    MAX_UPLOAD_BYTES = (4 if CLOUD else 10) * 1024 * 1024


if Config.CLOUD:
    if Config.SESSION_COOKIE_SECURE or os.getenv("SMARTDOC_ENV") != "cloud":
        source = os.environ
    else:
        source = dotenv_values(ROOT / "database" / ".env.cloud", encoding="utf-8-sig", interpolate=False)
        Config.SECRET_KEY = source.get("SECRET_KEY")
    for key, value in cloud_settings(source).items():
        setattr(Config, key, value)
    if Config.SESSION_COOKIE_SECURE and Config.MYSQL_USER.lower() == "root":
        raise RuntimeError("Vercel requires a limited MySQL account")
    del source, key, value
else:
    Config.MYSQL_HOST = os.getenv("MYSQL_HOST")
    Config.MYSQL_PORT = int(os.getenv("MYSQL_PORT") or 0)
    Config.MYSQL_USER = os.getenv("MYSQL_USER")
    Config.MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    Config.MYSQL_DATABASE = os.getenv("MYSQL_DATABASE")
    Config.MYSQL_TLS = {}

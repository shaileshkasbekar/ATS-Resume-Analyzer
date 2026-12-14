import os
from urllib.parse import parse_qs, unquote, urlparse

from dotenv import load_dotenv

load_dotenv()


def _mysql_from_url():
    """
    Online hosts (Railway) give one MYSQL_URL like
    mysql://user:password@host:port/database. Its parts are used
    when the separate MYSQL_* settings are not set.
    """

    url = ""

    for name in ("MYSQL_URL", "MYSQL_PUBLIC_URL", "DATABASE_URL"):
        value = (os.getenv(name) or "").strip()
        if value.startswith("mysql"):
            url = value
            break
        if value:
            # Usually an unresolved Railway reference such as ${{MySQL.MYSQL_URL}}
            print(f"WARNING: {name} is set but is not a mysql:// address "
                  f"(it starts with {value[:10]!r}). Check the variable reference.")

    if not url:
        return {}

    return mysql_url_parts(url)


def mysql_url_parts(url):
    """mysql://user:password@host:port/database?ssl-mode=REQUIRED -> MYSQL_* settings."""

    parts = urlparse(url)
    query = {k.lower(): v[0].lower() for k, v in parse_qs(parts.query).items()}
    ssl = query.get("ssl-mode") or query.get("sslmode") or query.get("ssl") or ""

    return {
        "MYSQL_HOST": parts.hostname,
        "MYSQL_PORT": str(parts.port or 3306),
        "MYSQL_USER": unquote(parts.username or ""),
        "MYSQL_PASSWORD": unquote(parts.password or ""),
        "MYSQL_DATABASE": parts.path.lstrip("/") or None,
        "MYSQL_SSL": "1" if ssl in ("required", "verify_ca", "verify_identity", "true", "1") else None,
    }


def _ca_bundle():
    """Trusted certificate authorities: the system's on Linux hosts, else certifi's."""

    for path in ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/cert.pem"):
        if os.path.exists(path):
            return path

    try:
        import certifi
        return certifi.where()
    except ImportError:
        return None


def mysql_connect_args(settings, database=True):
    """
    Arguments for mysql.connector.connect(). Cloud databases such as TiDB Cloud require an
    encrypted (TLS) connection with a verified certificate: on for *.tidbcloud.com hosts,
    MYSQL_SSL=1, or ?ssl-mode=REQUIRED in the URL; off for a local or Railway MySQL.
    """

    args = {"host": settings["MYSQL_HOST"], "port": int(settings["MYSQL_PORT"]),
            "user": settings["MYSQL_USER"], "password": settings["MYSQL_PASSWORD"]}

    if database and settings.get("MYSQL_DATABASE"):
        args["database"] = settings["MYSQL_DATABASE"]

    ssl = str(settings.get("MYSQL_SSL") or "").strip()
    if ssl == "1" or (ssl != "0" and str(settings["MYSQL_HOST"] or "").endswith(".tidbcloud.com")):
        args.update(ssl_ca=os.getenv("MYSQL_SSL_CA") or _ca_bundle(), ssl_verify_cert=True, ssl_verify_identity=True)

    return args


_URL = _mysql_from_url()


def _setting(name, default):
    # 1. MYSQL_HOST etc.  2. parts of MYSQL_URL  3. Railway's own names
    #    (MYSQLHOST, MYSQLPORT, ...)  4. the local default
    railway_name = name.replace("MYSQL_", "MYSQL")
    return os.getenv(name) or _URL.get(name) or os.getenv(railway_name) or default


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")

    MYSQL_HOST = _setting("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(_setting("MYSQL_PORT", "3306"))
    MYSQL_USER = _setting("MYSQL_USER", "root")
    MYSQL_PASSWORD = _setting("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = _setting("MYSQL_DATABASE", "ats_resume_analyzer_v2")
    MYSQL_SSL = os.getenv("MYSQL_SSL") or _URL.get("MYSQL_SSL") or ""

    @classmethod
    def mysql_args(cls, database=True, **overrides):
        """Connection arguments for this app's database (TLS when the host needs it)."""

        settings = {name: getattr(cls, name) for name in
                    ("MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE", "MYSQL_SSL")}
        args = mysql_connect_args(settings, database=database)
        args.update(overrides)
        return args

    # Private folder (not under static/), so resumes are never
    # downloadable by URL. Older uploads in static/uploads are
    # blocked by security.py.
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "uploads")

    # Set SESSION_COOKIE_SECURE=1 in .env when the site runs on HTTPS
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"

    MAX_CONTENT_LENGTH = 5 * 1024 * 1024

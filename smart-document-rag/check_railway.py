"""Read-only connectivity check. Never print exception text or connection settings."""
import os
import socket
import ssl

import pymysql


def main():
    os.environ["SMARTDOC_ENV"] = "cloud"
    try:
        from app import create_app
        app = create_app()
        from models import connection

        if not app.config["CLOUD"]:
            raise RuntimeError("Cloud mode required")
        with app.app_context(), connection().cursor() as cursor:
            cursor.execute("SHOW SESSION STATUS WHERE Variable_name IN ('Ssl_version', 'Ssl_cipher')")
            tls = {row["Variable_name"]: row["Value"] for row in cursor.fetchall()}
            if not tls.get("Ssl_cipher") or tls.get("Ssl_version") not in ("TLSv1.2", "TLSv1.3"):
                raise RuntimeError("TLS required")
            print("Verified TLS:", tls["Ssl_version"], tls["Ssl_cipher"])
            cursor.execute("SELECT VERSION() AS version, DATABASE() = %s AS selected, "
                           "@@max_allowed_packet AS packet", (app.config["MYSQL_DATABASE"],))
            info = cursor.fetchone()
            if not info["selected"]:
                raise RuntimeError("Wrong database")
            print("MySQL:", info["version"], "max_allowed_packet:", info["packet"])
            cursor.execute("SELECT COUNT(*) AS total FROM information_schema.tables "
                           "WHERE table_schema = DATABASE()")
            print("Visible tables/views:", cursor.fetchone()["total"])
    except Exception as error:
        cause = error
        while cause:
            if isinstance(cause, socket.gaierror):
                print("DNS failed. Check MYSQL_HOST in Railway TCP Proxy.")
                return 1
            if isinstance(cause, ssl.SSLCertVerificationError):
                print("Certificate verification failed. Code:", getattr(cause, "verify_code", "pin mismatch"))
                return 1
            cause = cause.__cause__ or cause.__context__
        code = error.args[0] if isinstance(error, pymysql.MySQLError) and error.args and isinstance(error.args[0], int) else None
        print("Connection check failed:", type(error).__name__, code or "")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

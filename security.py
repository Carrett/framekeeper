"""Access controls for the web UI and its JSON API."""

from hmac import compare_digest
from ipaddress import ip_address
from urllib.parse import urlsplit

from flask import abort, request


def is_loopback(address):
    if address == "localhost":
        return True
    try:
        return ip_address(address).is_loopback
    except ValueError:
        return False


def configure_security(app, *, bind_host, trusted_hosts, password):
    trusted_hosts = {host.lower().strip("[]") for host in trusted_hosts}
    if not password and (
        not is_loopback(bind_host) or any(not is_loopback(host) for host in trusted_hosts)
    ):
        raise RuntimeError("Set FRAMEKEEPER_PASSWORD before enabling non-local access")

    allowed_hosts = {"localhost", "127.0.0.1", "::1", *trusted_hosts}

    @app.before_request
    def check_request():
        # Werkzeug checks Host syntax. Compare the parsed hostname exactly,
        # without the port, including bracketed IPv6 addresses.
        try:
            hostname = urlsplit(f"//{request.host}").hostname
        except ValueError:
            abort(400)
        if hostname not in allowed_hosts:
            abort(400)
        if password:
            credentials = request.authorization
            if (
                credentials is None
                or credentials.type != "basic"
                or credentials.username != "framekeeper"
                or not compare_digest(
                    (credentials.password or "").encode("utf-8"), password.encode("utf-8")
                )
            ):
                return (
                    "Authentication required",
                    401,
                    {"WWW-Authenticate": 'Basic realm="Framekeeper", charset="UTF-8"'},
                )
        elif not is_loopback(request.remote_addr):
            abort(403)

        # A browser cannot send a custom header cross-origin without CORS
        # permission, which Framekeeper deliberately does not grant.
        if request.method not in {"GET", "HEAD", "OPTIONS"} and (
            request.headers.get("X-Framekeeper-Request") != "1" or not request.is_json
        ):
            return {"error": "A Framekeeper JSON request is required"}, 403

    @app.after_request
    def set_security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        if password or request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

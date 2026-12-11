# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Flask application."""

import logging

from flask import Flask
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from ddserver import db
from ddserver.config import Config
from ddserver.web import account, admin, auth, hosts, nic, public, signup

log = logging.getLogger(__name__)


def create_app(config: Config) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = config.web.secret_key
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    # Only send the session cookie over HTTPS, if ddserver is reached that way.
    app.config["SESSION_COOKIE_SECURE"] = config.web.base_url.startswith("https://")
    app.extensions["ddserver.config"] = config

    # Behind a reverse proxy, take the client address, scheme and host name from the
    # `X-Forwarded-*` headers of the proxy. Without a proxy, anyone could send them.
    if config.web.proxies:
        n = config.web.proxies
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)

    # Once at the start, as the pages and their links are just left out otherwise.
    for option in ("imprint_file", "privacy_file"):
        file = getattr(config.legal, option)
        if file and public.read_html(file) is None:
            log.warning("legal.%s: no text in %s", option, file)

    # config variables to be accessed in templates
    @app.context_processor
    def template_settings() -> dict[str, object]:
        config = app.extensions["ddserver.config"]
        return {
            "password_min_length": config.passwords.min_length,
            "signup_open": config.signup.mode != "closed",
            "captcha_enabled": config.captcha.enabled,
            "legal": config.legal,
            # For the links to the files of `[legal]`.
            "read_html": public.read_html,
        }

    CSRFProtect(app)

    engine = db.make_engine(config.database.url)
    db.check_schema(engine)
    db.init_app(app, engine)

    app.register_blueprint(public.blueprint)
    app.register_blueprint(auth.blueprint)
    app.register_blueprint(signup.blueprint)
    app.register_blueprint(hosts.blueprint)
    app.register_blueprint(account.blueprint)
    app.register_blueprint(admin.blueprint)
    app.register_blueprint(nic.blueprint)

    return app

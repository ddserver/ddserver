# SPDX-License-Identifier: AGPL-3.0-or-later
"""The endpoints of the update protocol (dyndns2)."""

import logging

from flask import Blueprint, Response, current_app, request

from ddserver import dns, updater
from ddserver.db import get_session
from ddserver.updater import ResponseCode
from ddserver.web.auth import log_auth_failure

log = logging.getLogger(__name__)

blueprint = Blueprint("nic", __name__, url_prefix="/nic")


@blueprint.get("/ip")
def ip():
    return _text(request.remote_addr)


@blueprint.get("/update")
def update():
    auth = request.authorization

    # Asks clients which do not send credentials on their first attempt to do so.
    if auth is None or auth.type != "basic":
        response = _text(updater.ResponseCode.BADAUTH, status=401)
        response.headers["WWW-Authenticate"] = 'Basic realm="ddserver"'
        return response

    username = auth.username or ""
    hostnames = request.args.get("hostname", "")

    try:
        results = updater.update_many(
            get_session(),
            username,
            auth.password or "",
            hostnames,
            request.args.get("myip") or request.remote_addr,
        )
        get_session().commit()

        config = current_app.extensions["ddserver.config"]

        for result in results:
            if result.changed:
                dns.publish_host(get_session(), config.dns, result.changed)

    except Exception:
        log.exception("update failed")
        return _text(updater.ResponseCode.SERVER_ERROR)

    _log_results(username, hostnames, results)

    return _text("\n".join(str(result) for result in results))


def _log_results(
    username: str, hostnames: str, results: list[updater.Response]
) -> None:
    """Log the answer for each host: a change as info, no change as debug (clients
    send these every few minutes), failed logins for fail2ban, others as warnings.
    """
    if len(results) == 1 and results[0].code == ResponseCode.NUMHOST:
        log.warning("update from %s: numhost", request.remote_addr)
        return

    for hostname, result in zip(hostnames.split(","), results, strict=True):
        if result.code in (ResponseCode.BADAUTH, ResponseCode.NOHOST):
            log_auth_failure("update %s, user %r, host %r", result, username, hostname)
            continue

        if result.code == ResponseCode.GOOD:
            level = logging.INFO
        elif result.code == ResponseCode.NOCHG:
            level = logging.DEBUG
        else:
            level = logging.WARNING

        log.log(level, "update from %s: %r %s", request.remote_addr, hostname, result)


def _text(text: str, status: int = 200) -> Response:
    return Response(text, status, mimetype="text/plain")

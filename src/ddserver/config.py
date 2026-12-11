# SPDX-License-Identifier: AGPL-3.0-or-later
"""
Load and validate the config file.

The configuration is written in TOML. Its structure is described by the dataclasses
below: every section is a dataclass, every option a field. A field without a
default value is required.
"""

import dataclasses
import tomllib
import typing
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PATH = Path("/etc/ddserver/ddserver.toml")


class ConfigError(Exception):
    """The configuration file cannot be read or is invalid."""


@dataclass(frozen=True)
class WebConfig:
    secret_key: str
    # Public address of ddserver, for links in mails.
    base_url: str
    # Number of reverse proxies in front of ddserver,
    # whose `X-Forwarded-*` headers are trusted.
    proxies: int = 0
    # Addresses of /nic/ip on names with only an A or only an AAAA record, so
    # that clients can ask for their IPv4 or IPv6 address. For the client examples.
    ipv4_url: str = ""
    ipv6_url: str = ""

    def __post_init__(self):
        for option in ("base_url", "ipv4_url", "ipv6_url"):
            value = getattr(self, option)
            if (value or option == "base_url") and not value.startswith(
                ("http://", "https://")
            ):
                raise ConfigError(f"web.{option}: expected http:// or https://")

        if self.proxies < 0:
            raise ConfigError("web.proxies: expected 0 or more")


@dataclass(frozen=True)
class DatabaseConfig:
    # Four slashes: an absolute path. With three, it is relative to the current
    # working directory (e.g. `sqlite:///ddserver.db` for development).
    url: str = "sqlite:////var/lib/ddserver/ddserver.db"


@dataclass(frozen=True)
class PasswordConfig:
    # Minimum length of new passwords for users and hosts.
    min_length: int = 10

    def __post_init__(self):
        if self.min_length < 1:
            raise ConfigError("passwords.min_length: expected at least 1")


@dataclass(frozen=True)
class SignupConfig:
    # Who can sign up: `open` (anyone), `restricted` (addresses from `domains`) or
    # `closed` (admins add users).
    mode: str = "closed"
    # Mail domains for `restricted`, compared exactly (no subdomains).
    domains: tuple[str, ...] = ()
    # New accounts need the approval of an admin before the activation mail is sent.
    approval: bool = False
    # Mail all admins about each new sign-up.
    notify_admins: bool = True

    def __post_init__(self):
        if self.mode not in ("open", "restricted", "closed"):
            raise ConfigError("signup.mode: expected open, restricted or closed")

        if self.mode == "restricted" and not self.domains:
            raise ConfigError("signup.domains: required for mode restricted")


@dataclass(frozen=True)
class CaptchaConfig:
    # ALTCHA proof of work on login, sign-up and lost password pages.
    enabled: bool = False


@dataclass(frozen=True)
class MotdConfig:
    # HTML file shown on the start page, read on every request. Without one, or if
    # the file is missing or empty, nothing is shown.
    file: str = ""
    # Show it to every visitor, not only to logged-in users.
    public: bool = False


@dataclass(frozen=True)
class LegalConfig:
    # Imprint and privacy policy, linked at the bottom of every page. Either an HTML
    # file, which ddserver shows at /imprint or /privacy (read on every request), or
    # the URL of a page elsewhere. Without either, there is no link.
    imprint_file: str = ""
    imprint_url: str = ""
    privacy_file: str = ""
    privacy_url: str = ""

    def __post_init__(self):
        for page in ("imprint", "privacy"):
            file = getattr(self, f"{page}_file")
            url = getattr(self, f"{page}_url")

            if file and url:
                raise ConfigError(f"legal.{page}_url: either {page}_file or {page}_url")

            if url and not url.startswith(("http://", "https://")):
                raise ConfigError(f"legal.{page}_url: expected http:// or https://")


@dataclass(frozen=True)
class HostsConfig:
    # Names which users cannot register.
    reserved: tuple[str, ...] = ()
    # Number of hosts per user, unless an admin sets another limit for that user.
    default_limit: int = 5


@dataclass(frozen=True)
class DnsConfig:
    # Address of the primary DNS server. Without one, nothing is published.
    server: str = ""
    port: int = 53
    key_name: str = ""
    key_secret: str = ""
    key_algorithm: str = "hmac-sha256"
    ttl: int = 60


@dataclass(frozen=True)
class MailConfig:
    # Address in the `From` header. Without one, no mail can be sent.
    sender: str = ""
    host: str = "localhost"
    port: int = 587
    # `starttls`, `tls` or `none`.
    security: str = "starttls"
    # Without a username, no login is attempted.
    username: str = ""
    password: str = ""

    def __post_init__(self):
        # A typo must not end up as mail without encryption.
        if self.security not in ("starttls", "tls", "none"):
            raise ConfigError("mail.security: expected starttls, tls or none")


@dataclass(frozen=True)
class LoggingConfig:
    # The least important messages to log: `debug`, `info`, `warning` or `error`.
    level: str = "info"

    def __post_init__(self):
        if self.level not in ("debug", "info", "warning", "error"):
            raise ConfigError("logging.level: expected debug, info, warning or error")


@dataclass(frozen=True)
class Config:
    web: WebConfig
    database: DatabaseConfig
    passwords: PasswordConfig
    signup: SignupConfig
    captcha: CaptchaConfig
    motd: MotdConfig
    legal: LegalConfig
    hosts: HostsConfig
    dns: DnsConfig
    mail: MailConfig
    logging: LoggingConfig


def load_config(path: Path) -> Config:
    """Read the configuration file at `path` and return it as a `Config`.

    Raises `ConfigError` with a message naming the offending option if the file
    cannot be read, is not valid TOML or does not match the expected structure.
    """
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)

    except OSError as e:
        raise ConfigError(f"{path}: cannot read file: {e.strerror}") from e

    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: invalid TOML: {e}") from e

    return _build(Config, data, prefix="")


def _build(cls, data: dict, prefix: str):
    """Create an instance of the dataclass `cls` from the TOML table `data`.

    prefix: the dotted name of the table (e.g. "web"), used in error messages.
    """
    fields = {field.name: field for field in dataclasses.fields(cls)}
    types = typing.get_type_hints(cls)

    for key in data.keys() - fields.keys():
        kind = "option" if prefix else "section"
        raise ConfigError(f"{_name(prefix, key)}: unknown {kind}")

    values = {}
    for name, field in fields.items():
        if name in data:
            values[name] = _convert(types[name], data[name], _name(prefix, name))

        elif dataclasses.is_dataclass(types[name]):
            # A missing section is treated as empty, so that its own defaults apply
            # and missing required options are reported by name.
            values[name] = _build(types[name], {}, _name(prefix, name))

        elif field.default is dataclasses.MISSING:
            raise ConfigError(f"{_name(prefix, name)}: missing required value")

    return cls(**values)


def _convert(expected: type, value, name: str):
    """Check that `value` has the expected type, and return it."""
    if dataclasses.is_dataclass(expected):
        if not isinstance(value, dict):
            raise ConfigError(f"{name}: expected a section, got a value")

        return _build(expected, value, name)

    if expected in (str, int, bool):
        if type(value) is not expected:
            raise ConfigError(
                f"{name}: expected {expected.__name__}, got {type(value).__name__}"
            )

        return value

    if expected == tuple[str, ...]:
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ConfigError(f"{name}: expected a list of strings")

        return tuple(value)

    raise TypeError(f"unsupported type in configuration declaration: {expected!r}")


def _name(prefix: str, key: str) -> str:
    return f"{prefix}.{key}" if prefix else key

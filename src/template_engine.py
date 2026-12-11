import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Optional

from jinja2 import Environment, FileSystemLoader, TemplateNotFound, pass_context
from jinja2.runtime import Context

from .money_format import format_money
from .paths import default_data_dir, resource_dir

logger = logging.getLogger(__name__)

BUILTIN_TEMPLATES_DIR = resource_dir() / "templates"
# Server template overrides are cached on disk so a restart without network
# still prints with the organisation's layouts. None = resolve the platform
# data directory at construction time (tests point this at a temp dir).
CACHE_DIR: Optional[Path] = None


def _filter_strftime(value: Any, fmt: str = "%d.%m.%Y %H:%M") -> str:
    """Format a datetime string or object."""
    if isinstance(value, str):
        from datetime import datetime

        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            # Timestamps arrive in UTC (…Z); convert to the agent's local time
            # zone before formatting, otherwise the ticket shows UTC (e.g. 2h
            # behind during CEST).
            if dt.tzinfo is not None:
                dt = dt.astimezone()
            return dt.strftime(fmt)
        except ValueError:
            return value
    if hasattr(value, "strftime"):
        return str(value.strftime(fmt))
    return str(value)


def _filter_rjust(value: Any, width: int, fillchar: str = " ") -> str:
    return str(value).rjust(width, fillchar)


def _filter_center(value: Any, width: int, fillchar: str = " ") -> str:
    return str(value).center(width, fillchar)


@pass_context
def _filter_currency(ctx: Context, value: Any, symbol: Optional[str] = None, decimals: int = 2) -> str:
    """Format a number as currency.

    Reads the job's ``currency`` descriptor from the template context (the
    ASCII code, separators and symbol position, never the Unicode symbol: the
    printers use CP437). A positional ``symbol`` is the fallback for old API
    versions that send no descriptor; a descriptor, when present, wins.

    The descriptor also wins over explicit filter arguments: with a descriptor,
    ``|currency("X", 0)`` still prints the job's currency with its
    ``minorUnits``. The built-in templates pass no arguments; an organization's
    own template that does will print the job's currency instead.

    Only template-level names are visible to the filter (job data and top-level
    ``{% set %}``); a ``currency`` set inside for/with/macro parameters is not
    seen. A malformed descriptor never raises: bad fields fall back to the
    German defaults.
    """
    descriptor = ctx.get("currency")
    if not isinstance(descriptor, Mapping):
        return format_money(value, symbol=symbol or "EUR", decimals=decimals)
    fmt = descriptor.get("format")
    if not isinstance(fmt, Mapping):
        fmt = {}
    minor_units = descriptor.get("minorUnits")
    decimal_sep = fmt.get("decimalSeparator")
    group_sep = fmt.get("groupSeparator")
    ascii_code = descriptor.get("ascii")
    code = descriptor.get("code")
    return format_money(
        value,
        symbol=(
            ascii_code
            if isinstance(ascii_code, str) and ascii_code
            else code
            if isinstance(code, str) and code
            else symbol or "EUR"
        ),
        decimal_sep=decimal_sep if isinstance(decimal_sep, str) else ",",
        group_sep=group_sep if isinstance(group_sep, str) else ".",
        symbol_first=fmt.get("symbolFirst") is True,
        decimals=minor_units if type(minor_units) is int and 0 <= minor_units <= 4 else decimals,
    )


class TemplateEngine:
    """Jinja2-based template engine with three-level fallback:
    1. Server templates (in memory, updated via WebSocket)
    2. Cached templates (on disk, persisted across restarts)
    3. Built-in default templates (shipped with agent)
    """

    def __init__(self, cache_dir: Optional[Path] = None) -> None:
        self._server_templates: dict[str, str] = {}
        self._cache_dir = cache_dir or CACHE_DIR or (default_data_dir() / "templates-cache")
        self._env = self._create_env()
        self._load_cached_templates()

    def _create_env(self) -> Environment:
        env = Environment(
            loader=FileSystemLoader(str(BUILTIN_TEMPLATES_DIR)),
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        env.filters["strftime"] = _filter_strftime
        env.filters["rjust"] = _filter_rjust
        env.filters["center"] = _filter_center
        env.filters["currency"] = _filter_currency

        # ESC/POS markup tags must survive Jinja rendering so the escpos_renderer
        # can pick them up. We expose them as globals that resolve to angle-bracket
        # markup (e.g. `<<BOLD>>`) — angle brackets don't collide with Jinja2's
        # `{{ ... }}` expression syntax, so closing tags `<</BOLD>>` and
        # argument-bearing tags `<<FEED:3>>` parse cleanly.
        env.globals.update(
            CUT="<<CUT>>",
            BOLD="<<BOLD>>",
            CENTER="<<CENTER>>",
            BIG="<<BIG>>",
            OPEN_DRAWER="<<OPEN_DRAWER>>",
        )
        return env

    def _load_cached_templates(self) -> None:
        """Load cached server templates from disk."""
        if not self._cache_dir.exists():
            return
        for path in self._cache_dir.glob("*.jinja2"):
            name = path.stem
            try:
                self._server_templates[name] = path.read_text(encoding="utf-8")
                logger.debug(f"Loaded cached template: {name}")
            except Exception as e:
                logger.warning(f"Failed to load cached template {name}: {e}")

    def render(self, template_name: str, data: dict[str, Any]) -> str:
        """Render a template with data using the fallback chain."""
        # 1. Server templates (memory)
        if template_name in self._server_templates:
            template = self._env.from_string(self._server_templates[template_name])
            return template.render(**data)

        # 2. Built-in templates (filesystem)
        try:
            template = self._env.get_template(f"{template_name}.jinja2")
            return template.render(**data)
        except TemplateNotFound:
            pass

        raise TemplateNotFound(f"Template '{template_name}' not found in server templates, cache, or built-in defaults")

    def update_server_templates(self, templates: dict[str, str]) -> None:
        """Update server templates in memory and persist to disk cache."""
        for name, content in templates.items():
            self._server_templates[name] = content
            # Persist to disk
            try:
                self._cache_dir.mkdir(parents=True, exist_ok=True)
                cache_path = self._cache_dir / f"{name}.jinja2"
                cache_path.write_text(content, encoding="utf-8")
                logger.info(f"Cached server template: {name}")
            except Exception as e:
                logger.warning(f"Failed to cache template {name}: {e}")

    def get_available_templates(self) -> list[str]:
        """List all available template names."""
        names = set(self._server_templates.keys())
        # Add built-in templates
        for path in BUILTIN_TEMPLATES_DIR.glob("*.jinja2"):
            names.add(path.stem)
        return sorted(names)

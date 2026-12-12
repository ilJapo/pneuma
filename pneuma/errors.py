"""Error type, code registry and logger helper (CONTRACTS C9).

Codes are ``E-<MOD>-<nnnn>`` (errors) or ``W-<MOD>-<nnnn>`` (warnings). A message must be
actionable: what is wrong, where, and how to fix it. Modules never ``print``: they use
``get_logger("<module>")`` (logger name ``pneuma.<module>``).
"""

from __future__ import annotations

import logging
import re

_CODE_RE = re.compile(r"^[EW]-[A-Z]{2,5}-\d{4}$")

#: code -> default message template. Owning agents register more with ``register_code``.
#: NOTE: the simulation core (pneuma.doc / pneuma.mesh / pneuma_app.ui) already uses E-DOC-0000..0402,
#: E-MESH-0001..0501, E-UI-* and W-SIM-* with its own messages (always passed explicitly). The
#: ``contracts_v1`` document codes therefore live in the reserved block E-DOC-09xx / W-DOC-09xx.
CODES: dict[str, str] = {
    # DOC: design document (A00/A01)
    "E-DOC-0901": "Unknown reference: {what} does not exist. Create it or fix the id.",
    "E-DOC-0902": "Entity key and id differ: key {key!r}, id {id!r}. Make them equal.",
    "E-DOC-0903": "Invalid value for {field}: {detail}.",
    "E-DOC-0904": "Malformed or incompatible document: {detail}.",
    "E-DOC-0905": "Chamber {id!r} has no members: add the ribs/panels/welds that enclose it.",
    "W-DOC-0901": "Fabric {id!r} has source 'TODO(source)': fine for experiments, forbidden in release presets.",
    # MESH: compilation (A02)
    "E-MESH-0401": "Chamber {id!r} is flat (V0={v0:.3g} m^3): leave an initial gap of at least 1% of its smallest side.",
    "E-MESH-0402": "Chamber {id!r} is not closed: the signed boundary does not sum to zero.",
    "E-MESH-0403": "SimModel field {field} has wrong shape or dtype: {detail}.",
    # SOLV: backends (A05/A06)
    "E-SOLV-0001": "Backend has no model loaded: call load() first.",
    "E-SOLV-0002": "Buffer {field} does not match the model: {detail}.",
    "W-SOLV-0101": "Unknown control name {name!r} ignored.",
    # CMD: session commands (A09)
    "E-CMD-0001": "Invalid command: {detail}.",
    "E-CMD-0002": "Unknown command {cmd!r}. Known commands: {known}.",
}


class PneumaError(Exception):
    """Base class of every Pneuma exception. ``code`` is ``E-...`` or ``W-...``."""

    def __init__(self, code: str, message: str | None = None, **context: object) -> None:
        if not _CODE_RE.match(code):
            raise ValueError(f"malformed error code {code!r}; expected E-<MOD>-<nnnn>")
        self.code = code
        self.context = dict(context)
        self.message = message if message is not None else describe(code, **context)
        super().__init__(f"{code}: {self.message}")

    @property
    def severity(self) -> str:
        return "error" if self.code.startswith("E") else "warning"


def register_code(code: str, template: str) -> None:
    """Register an error/warning code. Re-registering with a different text is refused."""
    if not _CODE_RE.match(code):
        raise ValueError(f"malformed error code {code!r}; expected E-<MOD>-<nnnn>")
    old = CODES.get(code)
    if old is not None and old != template:
        raise ValueError(f"code {code} is already registered with a different message")
    CODES[code] = template


def describe(code: str, **context: object) -> str:
    """Message of ``code`` formatted with ``context`` (missing keys are left visible)."""
    template = CODES.get(code, "(unregistered code)")

    class _Safe(dict):
        def __missing__(self, key: str) -> str:
            return "{" + key + "}"

    return template.format_map(_Safe(context))


def get_logger(module: str) -> logging.Logger:
    """Logger named ``pneuma.<module>``."""
    return logging.getLogger(f"pneuma.{module}")

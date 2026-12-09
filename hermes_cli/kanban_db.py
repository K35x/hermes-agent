"""Compatibility shim for the frozen old-updater surface.

The kanban feature is removed. An updater shipped before the removal can still
lazy-import this module and ``kanban_home`` while it swaps the checkout; every
other name in this module is gone. Nothing here is used by the running app.
"""
from __future__ import annotations

import os
from pathlib import Path

from hermes_constants import get_default_hermes_root


def kanban_home() -> Path:
    override = os.environ.get("HERMES_KANBAN_HOME", "").strip()
    if override:
        return Path(override).expanduser()
    return get_default_hermes_root()

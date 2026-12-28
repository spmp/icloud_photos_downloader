"""The plugin manager for this run, so download code can call hooks with one line.

The command line sets it up (``prepare`` while parsing, ``activate`` once the options
are valid); everything else only calls ``call_hook``, which does nothing without plugins.
Kept apart from the download code so that upstream changes there merge with few conflicts.
"""

import logging
from argparse import Namespace
from typing import TYPE_CHECKING, Any, Sequence

if TYPE_CHECKING:
    from icloudpd.config import GlobalConfig, UserConfig
    from icloudpd.plugins.manager import PluginManager

_prepared: "PluginManager | None" = None
_active: "PluginManager | None" = None


def prepare(manager: "PluginManager | None") -> None:
    """The manager built while parsing the command line, with the plugins' own options."""
    global _prepared
    _prepared = manager


def prepared() -> "PluginManager | None":
    return _prepared


def activate(manager: "PluginManager | None") -> None:
    global _active
    _active = manager


def active() -> "PluginManager | None":
    return _active


def configure(global_config: "GlobalConfig", user_configs: "Sequence[UserConfig]") -> None:
    """Give the enabled plugins the runtime configuration; they are configured once."""
    if _active is not None:
        _active.set_plugin_config(_active.plugin_config or Namespace(), global_config, user_configs)


def call_hook(logger: logging.Logger, hook_name: str, **kwargs: Any) -> None:
    """Call a hook on every enabled plugin. A failing plugin never stops a download."""
    if _active is None:
        return
    try:
        _active.call_hook(hook_name, **kwargs)
    except Exception as error:
        logger.error("Error in plugin hook %s: %s", hook_name, error, exc_info=True)


def run_completed(logger: logging.Logger, dry_run: bool) -> None:
    """End of a run: the last hook, then every plugin cleans up."""
    if _active is None:
        return
    call_hook(logger, "on_run_completed", dry_run=dry_run)
    try:
        _active.cleanup_all()
    except Exception as error:
        logger.error("Error in plugin cleanup: %s", error, exc_info=True)

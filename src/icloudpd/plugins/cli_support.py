"""Command-line support for plugins: --plugin, --plugins-list, --plugin-help and plugin options.

Lives apart from cli.py so that upstream changes there merge with few conflicts.
"""

import argparse
import logging
import sys
from typing import Sequence

from icloudpd.plugins import runtime
from icloudpd.plugins.manager import PluginManager


def add_plugin_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("Plugin Options")
    group.add_argument(
        "--plugin",
        action="append",
        dest="plugins",
        metavar="NAME",
        help="Enable a plugin (can be used multiple times)",
    )
    group.add_argument(
        "--plugins-list", action="store_true", help="List available plugins and exit"
    )
    group.add_argument("--plugin-help", metavar="NAME", help="Show help for a specific plugin")


def _discover(args: Sequence[str]) -> PluginManager:
    manager = PluginManager()
    plugin_logger = logging.getLogger("icloudpd.plugins.manager")
    was_disabled = plugin_logger.disabled
    if "--only-print-filenames" in args:
        plugin_logger.disabled = True
    try:
        manager.discover()
    finally:
        plugin_logger.disabled = was_disabled
    return manager


def parse_plugin_args(
    args: Sequence[str], global_ns: argparse.Namespace, non_global_args: Sequence[str]
) -> list[str]:
    """Handle --plugins-list and --plugin-help (they print and exit), parse the enabled plugins'
    own options into global_ns, and return the arguments left for the user options.
    Plugins are only looked for when one of the plugin options is given."""
    if not (global_ns.plugins or global_ns.plugins_list or global_ns.plugin_help is not None):
        runtime.prepare(None)
        return list(non_global_args)
    manager = _discover(args)

    if global_ns.plugins_list:
        print("Available plugins:")
        if not manager.list_available():
            print("  (none installed)")
        for name in manager.list_available():
            try:
                print(f"  {name}: {manager.get_plugin_info(name)['description']}")
            except Exception as error:
                print(f"  {name}: (error loading: {error})")
        sys.exit(0)

    if global_ns.plugin_help is not None:
        name = global_ns.plugin_help
        if name in manager.available:
            plugin = manager.available[name]()
            print(f"\n{plugin.name} Plugin - {plugin.description}")
            print(f"Version: {plugin.version}\n")
            help_parser = argparse.ArgumentParser(add_help=False)
            plugin.add_arguments(help_parser)
            help_parser.print_help()
        else:
            print(f"Plugin '{name}' not found")
            print(f"Available: {', '.join(manager.list_available())}")
        sys.exit(0)

    remaining = list(non_global_args)
    enabled = global_ns.plugins or []
    if enabled:
        plugin_parser = argparse.ArgumentParser(
            exit_on_error=False, add_help=False, allow_abbrev=False
        )
        manager.add_plugin_arguments(plugin_parser, enabled)
        plugin_ns, remaining = plugin_parser.parse_known_args(remaining)
        for key, value in vars(plugin_ns).items():
            setattr(global_ns, key, value)
        manager.set_plugin_config(global_ns)
    runtime.prepare(manager)
    return remaining


def enable_plugins(plugins: Sequence[str]) -> str | None:
    """Enable the plugins named on the command line; an error message if one cannot be."""
    manager = runtime.prepared()
    if not plugins or manager is None:
        runtime.activate(None)
        return None
    for name in plugins:
        try:
            manager.enable(name)
        except KeyError as error:
            return f"Error: {error}"
        except Exception as error:
            return f"Failed to enable plugin {name}: {error}"
    runtime.activate(manager)
    return None

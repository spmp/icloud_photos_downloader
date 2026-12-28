"""Plugin hooks are called from a real (recorded) download run. spmp fork."""

import inspect
import os
from argparse import Namespace
from typing import Any, ClassVar, Sequence
from unittest import TestCase, mock

from icloudpd.plugins import runtime
from icloudpd.plugins.base import IcloudpdPlugin
from icloudpd.plugins.manager import PluginManager
from pyicloud_ipd.services.photos import PhotoAsset
from pyicloud_ipd.version_size import VersionSize
from tests.helpers import path_from_project_root, run_icloudpd_test


class RecorderPlugin(IcloudpdPlugin):
    calls: ClassVar[list[tuple[str, str]]] = []

    @property
    def name(self) -> str:
        return "recorder"

    @property
    def version(self) -> str:
        return "1"

    @property
    def description(self) -> str:
        return "Records hook calls"

    def configure(
        self, config: Namespace, global_config: Any = None, user_configs: Any = None
    ) -> None:
        RecorderPlugin.calls.append(("configure", str(len(user_configs or []))))

    def _record(self, hook: str, download_path: str) -> None:
        RecorderPlugin.calls.append((hook, os.path.basename(download_path)))

    def on_download_exists(
        self,
        download_path: str,
        photo_filename: str,
        requested_size: VersionSize,
        photo: PhotoAsset,
        dry_run: bool,
    ) -> None:
        self._record("on_download_exists", download_path)

    def on_download_downloaded(
        self,
        download_path: str,
        photo_filename: str,
        requested_size: VersionSize,
        photo: PhotoAsset,
        dry_run: bool,
    ) -> None:
        self._record("on_download_downloaded", download_path)

    def on_download_complete(
        self,
        download_path: str,
        photo_filename: str,
        requested_size: VersionSize,
        photo: PhotoAsset,
        dry_run: bool,
    ) -> None:
        self._record("on_download_complete", download_path)

    def on_download_all_sizes_complete(self, photo: PhotoAsset, dry_run: bool) -> None:
        RecorderPlugin.calls.append(("on_download_all_sizes_complete", ""))

    def on_run_completed(self, dry_run: bool) -> None:
        RecorderPlugin.calls.append(("on_run_completed", str(dry_run)))

    def cleanup(self) -> None:
        RecorderPlugin.calls.append(("cleanup", ""))


original_discover = PluginManager.discover


def discover_with_recorder(self: PluginManager) -> None:
    original_discover(self)
    self.available["recorder"] = RecorderPlugin


class PluginHooksTestCase(TestCase):
    def setUp(self) -> None:
        self.root_path = path_from_project_root(__file__)
        self.fixtures_path = os.path.join(self.root_path, "fixtures")
        RecorderPlugin.calls = []

    def tearDown(self) -> None:
        runtime.activate(None)
        runtime.prepare(None)

    def run_with_recorder(
        self, base_dir: str, extra: Sequence[str] = (), sidecars: bool = False
    ) -> None:
        downloaded = [("2018/07/31", "IMG_7409.JPG")]
        if sidecars:
            downloaded += [
                ("2018/07/30", "IMG_7408.JPG.xmp"),
                ("2018/07/30", "IMG_7407.JPG.xmp"),
                ("2018/07/31", "IMG_7409.JPG.xmp"),
            ]
        with mock.patch.object(PluginManager, "discover", discover_with_recorder):
            _, result = run_icloudpd_test(
                self.assertEqual,
                self.root_path,
                base_dir,
                "listing_photos.yml",
                [("2018/07/30", "IMG_7408.JPG", 1151066), ("2018/07/30", "IMG_7407.JPG", 656257)],
                downloaded,
                [
                    "--plugin",
                    "recorder",
                    "--username",
                    "jdoe@gmail.com",
                    "--password",
                    "password1",
                    "--recent",
                    "5",
                    "--skip-videos",
                    "--skip-live-photos",
                    "--no-progress-bar",
                    "--threads-num",
                    "1",
                    *extra,
                ],
            )
        self.assertEqual(result.exit_code, 0, result.output)

    def of(self, hook: str) -> list[str]:
        return [name for called, name in RecorderPlugin.calls if called == hook]

    def test_hooks_follow_each_file_and_the_run(self) -> None:
        self.run_with_recorder(os.path.join(self.fixtures_path, inspect.stack()[0][3]))

        self.assertEqual(self.of("configure"), ["1"])
        self.assertEqual(self.of("on_download_downloaded"), ["IMG_7409.JPG"])
        self.assertEqual(sorted(self.of("on_download_exists")), ["IMG_7407.JPG", "IMG_7408.JPG"])
        for name in ["IMG_7407.JPG", "IMG_7408.JPG", "IMG_7409.JPG"]:
            self.assertIn(name, self.of("on_download_complete"))
        # each file is complete only after it was found or downloaded
        downloaded_at = RecorderPlugin.calls.index(("on_download_downloaded", "IMG_7409.JPG"))
        completed_at = RecorderPlugin.calls.index(("on_download_complete", "IMG_7409.JPG"))
        self.assertLess(downloaded_at, completed_at)
        self.assertEqual(
            len(self.of("on_download_all_sizes_complete")), len(self.of("on_download_complete"))
        )
        self.assertEqual(self.of("on_run_completed"), ["False"])
        self.assertEqual(RecorderPlugin.calls[-1], ("cleanup", ""))

    def test_hooks_are_called_with_xmp_sidecars_too(self) -> None:
        # The sidecar code can end a file's turn early; the file must still be complete
        self.run_with_recorder(
            os.path.join(self.fixtures_path, inspect.stack()[0][3]), ["--xmp-sidecar"], True
        )
        for name in ["IMG_7407.JPG", "IMG_7408.JPG", "IMG_7409.JPG"]:
            self.assertIn(name, self.of("on_download_complete"))

    def test_unknown_plugin_stops_with_exit_code_2(self) -> None:
        from tests.helpers import run_main

        result = run_main(["--plugin", "nope", "--username", "a", "-d", "/tmp"])
        self.assertEqual(result.exit_code, 2)
        self.assertIn("nope", result.output)

"""--until-skip-created-before stops the listing at the first asset that is too old. spmp fork."""

import inspect
import os
from typing import List, Tuple
from unittest import TestCase

from icloudpd.cli import parse
from tests.helpers import path_from_project_root, run_icloudpd_test

PARAMS = [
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
    "--skip-created-before",
    "2018-07-31",
]


class UntilSkipCreatedBeforeTestCase(TestCase):
    def setUp(self) -> None:
        self.root_path = path_from_project_root(__file__)
        self.fixtures_path = os.path.join(self.root_path, "fixtures")

    def test_option_parses(self) -> None:
        _, users = parse(["--username", "a", "-d", "/a"])
        self.assertFalse(users[0].until_skip_created_before)
        _, users = parse(["--username", "a", "-d", "/a", "--until-skip-created-before"])
        self.assertTrue(users[0].until_skip_created_before)

    def test_stops_at_the_first_asset_created_before(self) -> None:
        base_dir = os.path.join(self.fixtures_path, inspect.stack()[0][3])
        files_to_create: List[Tuple[str, str, int]] = []
        data_dir, result = run_icloudpd_test(
            self.assertEqual,
            self.root_path,
            base_dir,
            "listing_photos.yml",
            files_to_create,
            [("2018/07/31", "IMG_7409.JPG")],
            [*PARAMS, "--until-skip-created-before", "--log-level", "debug"],
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn(
            f"Downloading {os.path.join(data_dir, os.path.normpath('2018/07/31/IMG_7409.JPG'))}",
            result.output,
        )
        self.assertIn("Stopping. 'IMG_7408.JPG' created", result.output)
        # the older assets after it are not looked at
        self.assertNotIn("IMG_7407.JPG", result.output)

    def test_without_the_option_the_listing_goes_on(self) -> None:
        base_dir = os.path.join(self.fixtures_path, inspect.stack()[0][3])
        files_to_create: List[Tuple[str, str, int]] = []
        _, result = run_icloudpd_test(
            self.assertEqual,
            self.root_path,
            base_dir,
            "listing_photos.yml",
            files_to_create,
            [("2018/07/31", "IMG_7409.JPG")],
            [*PARAMS, "--log-level", "debug"],
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertNotIn("Stopping.", result.output)
        self.assertIn("IMG_7407.JPG", result.output)

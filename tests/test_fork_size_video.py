"""--size-video picks video sizes apart from --size. spmp fork."""

import inspect
import os
from unittest import TestCase

from icloudpd.cli import parse
from pyicloud_ipd.version_size import AssetVersionSize
from tests.helpers import path_from_project_root, run_icloudpd_test


class SizeVideoTestCase(TestCase):
    def setUp(self) -> None:
        self.root_path = path_from_project_root(__file__)
        self.fixtures_path = os.path.join(self.root_path, "fixtures")

    def test_parse(self) -> None:
        _, users = parse(["--username", "a", "-d", "/a"])
        self.assertIsNone(users[0].video_sizes)
        _, users = parse(
            ["--username", "a", "-d", "/a", "--size-video", "medium", "--size-video", "Thumb"]
        )
        self.assertEqual(users[0].video_sizes, [AssetVersionSize.MEDIUM, AssetVersionSize.THUMB])

    def run_dry(self, base_dir: str, extra: list[str], cassette: str = "listing_videos.yml") -> str:
        _, result = run_icloudpd_test(
            self.assertEqual,
            self.root_path,
            base_dir,
            cassette,
            [],
            [],
            [
                "--username",
                "jdoe@gmail.com",
                "--password",
                "password1",
                "--recent",
                "4",
                "--no-progress-bar",
                "--threads-num",
                "1",
                # lists the files without fetching them (the recording has no medium video data)
                "--only-print-filenames",
                *extra,
            ],
        )
        self.assertEqual(result.exit_code, 0, result.output)
        return result.output

    def test_videos_use_size_video(self) -> None:
        output = self.run_dry(
            os.path.join(self.fixtures_path, inspect.stack()[0][3]),
            ["--skip-photos", "--size-video", "medium"],
        )
        self.assertIn("IMG_7405-medium.MOV", output)
        self.assertNotIn("IMG_7405.MOV", output)

    def test_without_size_video_videos_follow_size(self) -> None:
        output = self.run_dry(
            os.path.join(self.fixtures_path, inspect.stack()[0][3]), ["--skip-photos"]
        )
        self.assertIn("IMG_7405.MOV", output)
        self.assertNotIn("-medium.MOV", output)

    def test_photos_keep_size(self) -> None:
        # a real download: the photo gets the --size version, not --size-video's
        _, result = run_icloudpd_test(
            self.assertEqual,
            self.root_path,
            os.path.join(self.fixtures_path, inspect.stack()[0][3]),
            "listing_photos.yml",
            [("2018/07/30", "IMG_7408.JPG", 1151066), ("2018/07/30", "IMG_7407.JPG", 656257)],
            [("2018/07/31", "IMG_7409.JPG")],
            [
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
                "--size-video",
                "medium",
            ],
        )
        self.assertEqual(result.exit_code, 0, result.output)

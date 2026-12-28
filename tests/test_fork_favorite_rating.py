"""--favorite-to-rating writes a rating for favourites into EXIF and the XMP sidecar. spmp fork."""

import glob
import inspect
import logging
import os
import shutil
import tempfile
from typing import Any, Sequence
from unittest import TestCase, mock

import piexif

from icloudpd import favorite_rating
from icloudpd.xmp_sidecar import build_metadata
from tests.helpers import (
    DEFAULT_ENV,
    calc_cookie_dir,
    calc_data_dir,
    calc_vcr_dir,
    path_from_project_root,
    recreate_path,
    run_icloudpd_test,
    run_main_env,
    run_with_cassette,
)
from tests.test_exif_datetime import jpeg

LOGGER = logging.getLogger("icloudpd-test-favorite-rating")


def record(favorite: int = 1, hidden: int = 0, deleted: int = 0) -> dict[str, Any]:
    return {
        "fields": {
            "isFavorite": {"value": favorite},
            "isHidden": {"value": hidden},
            "isDeleted": {"value": deleted},
        }
    }


class FavoriteRuleTestCase(TestCase):
    def test_favourite_that_is_not_hidden_or_deleted(self) -> None:
        self.assertTrue(favorite_rating.is_favorite(record()))
        self.assertFalse(favorite_rating.is_favorite(record(favorite=0)))
        self.assertFalse(favorite_rating.is_favorite(record(hidden=1)))
        self.assertFalse(favorite_rating.is_favorite(record(deleted=1)))
        self.assertFalse(favorite_rating.is_favorite({"fields": {}}))

    def test_rating_only_with_the_option(self) -> None:
        self.assertEqual(favorite_rating.rating_for(record(), 3), 3)
        self.assertIsNone(favorite_rating.rating_for(record(), None))
        self.assertIsNone(favorite_rating.rating_for(record(), 0))
        self.assertIsNone(favorite_rating.rating_for(record(favorite=0), 3))

    def test_xmp_rating(self) -> None:
        self.assertEqual(build_metadata(record()).Rating, 5)  # upstream's default
        rated = favorite_rating.xmp_record(record(), 2)
        self.assertEqual(build_metadata(rated).Rating, 2)
        self.assertEqual(build_metadata(favorite_rating.xmp_record(record(hidden=1), 2)).Rating, -1)
        self.assertIsNone(build_metadata(favorite_rating.xmp_record(record(favorite=0), 2)).Rating)


class ExifRatingTestCase(TestCase):
    def setUp(self) -> None:
        handle, self.path = tempfile.mkstemp(suffix=".JPG")
        os.close(handle)

    def tearDown(self) -> None:
        os.remove(self.path)

    def write(self, rating: int | None = None) -> None:
        exif = piexif.dump({"0th": {} if rating is None else {favorite_rating.EXIF_RATING: rating}})
        with open(self.path, "wb") as file:
            file.write(jpeg(exif))

    def test_writes_rating_and_percent(self) -> None:
        self.write()
        self.assertTrue(favorite_rating.write_exif_rating(LOGGER, self.path, 4, False, False))
        tags = piexif.load(self.path)["0th"]
        self.assertEqual(tags[favorite_rating.EXIF_RATING], 4)
        self.assertEqual(tags[favorite_rating.EXIF_RATING_PERCENT], 75)

    def test_keeps_an_existing_rating_unless_overwrite(self) -> None:
        self.write(2)
        self.assertFalse(favorite_rating.write_exif_rating(LOGGER, self.path, 5, False, False))
        self.assertEqual(favorite_rating.read_exif_rating(LOGGER, self.path), 2)
        self.assertTrue(favorite_rating.write_exif_rating(LOGGER, self.path, 5, True, False))
        self.assertEqual(favorite_rating.read_exif_rating(LOGGER, self.path), 5)

    def test_keeps_file_times_when_asked(self) -> None:
        self.write()
        os.utime(self.path, (1_000_000, 1_000_000))
        favorite_rating.write_exif_rating(LOGGER, self.path, 3, False, True)
        self.assertEqual(os.stat(self.path).st_mtime, 1_000_000)

    def test_leaves_other_files_alone(self) -> None:
        heic = self.path + ".HEIC"
        shutil.copy(self.path, heic)
        try:
            self.assertFalse(favorite_rating.write_exif_rating(LOGGER, heic, 3, True, False))
        finally:
            os.remove(heic)

    def test_own_rating_is_recognised_for_the_size_check(self) -> None:
        self.write()
        icloud_size = os.path.getsize(self.path)
        favorite_rating.write_exif_rating(LOGGER, self.path, 3, False, False)
        local_size = os.path.getsize(self.path)
        self.assertTrue(
            favorite_rating.has_own_exif_rating(LOGGER, self.path, 3, local_size, icloud_size)
        )
        self.assertFalse(
            favorite_rating.has_own_exif_rating(LOGGER, self.path, 4, local_size, icloud_size)
        )
        self.assertFalse(
            favorite_rating.has_own_exif_rating(LOGGER, self.path, None, local_size, icloud_size)
        )
        # a rewrite can also make the file smaller; far off in size is another photo
        self.assertTrue(
            favorite_rating.has_own_exif_rating(LOGGER, self.path, 3, local_size, local_size + 3400)
        )
        self.assertFalse(
            favorite_rating.has_own_exif_rating(
                LOGGER, self.path, 3, local_size, local_size + 100_000
            )
        )


BASE_PARAMS = [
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
]
EXISTING = [("2018/07/30", "IMG_7408.JPG", 1151066), ("2018/07/30", "IMG_7407.JPG", 656257)]
all_favourites = mock.patch.object(favorite_rating, "is_favorite", return_value=True)


class FavoriteRatingDownloadTestCase(TestCase):
    """Recorded runs (listing_photos.yml) with every photo treated as a favourite"""

    def setUp(self) -> None:
        self.root_path = path_from_project_root(__file__)
        self.fixtures_path = os.path.join(self.root_path, "fixtures")

    def download(self, base_dir: str, extra: Sequence[str], sidecars: bool = False) -> str:
        downloaded = [("2018/07/31", "IMG_7409.JPG")]
        if sidecars:
            downloaded += [
                ("2018/07/30", "IMG_7408.JPG.xmp"),
                ("2018/07/30", "IMG_7407.JPG.xmp"),
                ("2018/07/31", "IMG_7409.JPG.xmp"),
            ]
        with all_favourites:
            data_dir, result = run_icloudpd_test(
                self.assertEqual,
                self.root_path,
                base_dir,
                "listing_photos.yml",
                EXISTING,
                downloaded,
                [*BASE_PARAMS, *extra],
            )
        self.assertEqual(result.exit_code, 0, result.output)
        return data_dir

    def test_downloaded_favourite_gets_the_rating(self) -> None:
        data_dir = self.download(
            os.path.join(self.fixtures_path, inspect.stack()[0][3]), ["--favorite-to-rating", "3"]
        )
        path = os.path.join(data_dir, "2018/07/31/IMG_7409.JPG")
        self.assertEqual(favorite_rating.read_exif_rating(LOGGER, path), 3)

    def test_without_the_option_nothing_is_written(self) -> None:
        data_dir = self.download(os.path.join(self.fixtures_path, inspect.stack()[0][3]), [])
        path = os.path.join(data_dir, "2018/07/31/IMG_7409.JPG")
        self.assertIsNone(favorite_rating.read_exif_rating(LOGGER, path))

    def test_sidecar_gets_the_rating(self) -> None:
        data_dir = self.download(
            os.path.join(self.fixtures_path, inspect.stack()[0][3]),
            ["--favorite-to-rating", "2", "--xmp-sidecar"],
            sidecars=True,
        )
        sidecars = glob.glob(os.path.join(data_dir, "2018", "*", "*", "*.xmp"))
        self.assertEqual(len(sidecars), 3, sidecars)
        for sidecar in sidecars:
            with open(sidecar, encoding="utf-8") as file:
                self.assertIn("<xmp:Rating>2</xmp:Rating>", file.read(), sidecar)

    def run_on_existing(self, base_dir: str, photo: str, extra: Sequence[str]) -> str:
        """A run where IMG_7409.JPG (a real JPEG, as iCloud sends it) is already on disk"""
        data_dir = calc_data_dir(base_dir)
        for path in [base_dir, data_dir]:
            recreate_path(path)
        cookie_dir = calc_cookie_dir(base_dir)
        shutil.copytree(calc_cookie_dir(self.root_path), cookie_dir)
        for folder, name, size in EXISTING:
            os.makedirs(os.path.join(data_dir, folder), exist_ok=True)
            with open(os.path.join(data_dir, folder, name), "wb") as file:
                file.write(b"\x00" * size)
        os.makedirs(os.path.join(data_dir, "2018/07/31"), exist_ok=True)
        shutil.copy2(photo, os.path.join(data_dir, "2018/07/31/IMG_7409.JPG"))
        with all_favourites:
            result = run_with_cassette(
                os.path.join(calc_vcr_dir(self.root_path), "listing_photos.yml"),
                lambda params: run_main_env(DEFAULT_ENV, params),
                ["-d", data_dir, "--cookie-directory", cookie_dir, *BASE_PARAMS, *extra],
            )
        self.assertEqual(result.exit_code, 0, result.output)
        return data_dir

    def icloud_copy(self) -> str:
        """IMG_7409.JPG as downloaded, without any rating"""
        data_dir = self.download(
            os.path.join(self.fixtures_path, inspect.stack()[1][3] + "_icloud"), []
        )
        return os.path.join(data_dir, "2018/07/31/IMG_7409.JPG")

    def test_existing_file_gets_the_rating_only_with_process_existing(self) -> None:
        photo = self.icloud_copy()
        base_dir = os.path.join(self.fixtures_path, inspect.stack()[0][3])

        data_dir = self.run_on_existing(base_dir, photo, ["--favorite-to-rating", "4"])
        path = os.path.join(data_dir, "2018/07/31/IMG_7409.JPG")
        self.assertIsNone(favorite_rating.read_exif_rating(LOGGER, path))

        os.utime(photo, (1_500_000_000, 1_500_000_000))
        data_dir = self.run_on_existing(
            base_dir, photo, ["--favorite-to-rating", "4", "--process-existing-favorites"]
        )
        self.assertEqual(favorite_rating.read_exif_rating(LOGGER, path), 4)
        self.assertEqual(os.stat(path).st_mtime, 1_500_000_000)

    def test_rated_file_is_not_downloaded_again(self) -> None:
        photo = self.icloud_copy()
        favorite_rating.write_exif_rating(LOGGER, photo, 3, False, False)
        base_dir = os.path.join(self.fixtures_path, inspect.stack()[0][3])
        data_dir = self.run_on_existing(base_dir, photo, ["--favorite-to-rating", "3"])
        self.assertEqual(sorted(os.listdir(os.path.join(data_dir, "2018/07/31"))), ["IMG_7409.JPG"])

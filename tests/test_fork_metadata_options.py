"""Options for favourite ratings and metadata, kept in the spmp fork (used by the Immich plugin)"""

from unittest import TestCase

from icloudpd.cli import parse
from tests.helpers import run_main


class MetadataOptionsTestCase(TestCase):
    def test_defaults(self) -> None:
        _, user_configs = parse(["--username", "abc", "-d", "/tmp"])
        self.assertIsNone(user_configs[0].favorite_to_rating)
        self.assertFalse(user_configs[0].process_existing_favorites)
        self.assertFalse(user_configs[0].metadata_overwrite)

    def test_favorite_to_rating_without_value_is_5(self) -> None:
        _, user_configs = parse(["--username", "abc", "-d", "/tmp", "--favorite-to-rating"])
        self.assertEqual(user_configs[0].favorite_to_rating, 5)

    def test_favorite_to_rating_with_value(self) -> None:
        _, user_configs = parse(["--username", "abc", "-d", "/tmp", "--favorite-to-rating", "1"])
        self.assertEqual(user_configs[0].favorite_to_rating, 1)

    def test_process_existing_favorites_and_overwrite(self) -> None:
        _, user_configs = parse(
            [
                "--username",
                "abc",
                "-d",
                "/tmp",
                "--favorite-to-rating",
                "4",
                "--process-existing-favorites",
                "--metadata-overwrite",
            ]
        )
        self.assertTrue(user_configs[0].process_existing_favorites)
        self.assertTrue(user_configs[0].metadata_overwrite)

    def test_options_apply_to_each_user(self) -> None:
        _, user_configs = parse(
            [
                "--favorite-to-rating",
                "3",
                "--username",
                "a",
                "-d",
                "/a",
                "--username",
                "b",
                "-d",
                "/b",
            ]
        )
        self.assertEqual([config.favorite_to_rating for config in user_configs], [3, 3])

    def test_process_existing_favorites_requires_favorite_to_rating(self) -> None:
        result = run_main(
            ["--username", "test@example.com", "-d", "/tmp", "--process-existing-favorites"]
        )
        self.assertEqual(result.exit_code, 2, "exit code")
        self.assertIn("--favorite-to-rating", result.output)

    def test_help_lists_the_options(self) -> None:
        result = run_main(["--help"])
        for option in [
            "--favorite-to-rating",
            "--process-existing-favorites",
            "--metadata-overwrite",
        ]:
            self.assertIn(option, result.output)

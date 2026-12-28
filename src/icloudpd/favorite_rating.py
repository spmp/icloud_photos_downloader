"""--favorite-to-rating: favourites get a star rating in EXIF (JPEG) and in the XMP sidecar.

spmp fork. Kept in one module so upstream changes elsewhere merge with few conflicts.
"""

import logging
import os
import struct
from typing import Any, Mapping

import piexif
from piexif._exceptions import InvalidImageDataError

# EXIF Rating (0-5) and RatingPercent, as Windows and most photo tools read them
EXIF_RATING = 18246
EXIF_RATING_PERCENT = 18249
_PERCENT = {0: 0, 1: 1, 2: 25, 3: 50, 4: 75, 5: 99}

# Set on the asset record handed to the XMP code, so the sidecar carries the chosen rating
XMP_RATING_KEY = "_spmpFavoriteRating"

# Writing the rating rewrites the whole EXIF block (piexif), which can make the JPEG larger or
# smaller by a few KB (an iPhone photo shrank 3.4 KB); a bigger difference is not our edit
MAX_RATING_SIZE_CHANGE = 64 * 1024


def _field(record: Mapping[str, Any], name: str) -> Any:
    fields = record.get("fields", {})
    value = fields.get(name) if isinstance(fields, Mapping) else None
    return value.get("value") if isinstance(value, Mapping) else None


def is_favorite(record: Mapping[str, Any]) -> bool:
    """A favourite that is neither hidden nor deleted (those are rejected, not rated)."""
    if _field(record, "isHidden") == 1 or _field(record, "isDeleted") == 1:
        return False
    return bool(_field(record, "isFavorite") == 1)


def rating_for(record: Mapping[str, Any], favorite_to_rating: int | None) -> int | None:
    """The rating to give this asset, or None when it gets none."""
    if not favorite_to_rating or not is_favorite(record):
        return None
    return favorite_to_rating


def xmp_record(record: dict[str, Any], favorite_to_rating: int | None) -> dict[str, Any]:
    """The record for the XMP sidecar: with the chosen rating when there is one."""
    rating = rating_for(record, favorite_to_rating)
    return record if rating is None else {**record, XMP_RATING_KEY: rating}


def is_jpeg(path: str) -> bool:
    return path.lower().endswith((".jpg", ".jpeg"))


def read_exif_rating(logger: logging.Logger, path: str) -> int | None:
    try:
        value = piexif.load(path).get("0th", {}).get(EXIF_RATING)
    except (ValueError, InvalidImageDataError, struct.error, OSError):
        logger.debug("Error reading EXIF rating for %s", path)
        return None
    return value if isinstance(value, int) else None


def write_exif_rating(
    logger: logging.Logger, path: str, rating: int, overwrite: bool, keep_times: bool
) -> bool:
    """Write the rating into a JPEG's EXIF. An existing rating stays unless overwrite is set.
    True when the file was changed. keep_times keeps the file's access and modified times."""
    if not is_jpeg(path):
        return False
    try:
        exif_dict = piexif.load(path)
        current = exif_dict.get("0th", {}).get(EXIF_RATING)
        if current == rating or (current is not None and not overwrite):
            return False
        times = os.stat(path) if keep_times else None
        exif_dict.setdefault("0th", {})[EXIF_RATING] = rating
        exif_dict["0th"][EXIF_RATING_PERCENT] = _PERCENT.get(rating, 0)
        piexif.insert(piexif.dump(exif_dict), path)
        if times is not None:
            os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
    except (ValueError, InvalidImageDataError, struct.error, OSError):
        logger.debug("Error setting EXIF rating for %s", path)
        return False
    logger.debug("Set EXIF rating %s for %s", rating, path)
    return True


def has_own_exif_rating(
    logger: logging.Logger, path: str, rating: int | None, local_size: int, icloud_size: int
) -> bool:
    """True when path looks like the iCloud file after this option wrote the rating into it.

    Writing the rating changes the JPEG's size, so the name-size check would otherwise take it
    for a different photo and download it again. It counts as ours only when it carries exactly
    the rating this asset gets (a favourite) and its size is within a few KB of iCloud's."""
    if rating is None or not is_jpeg(path):
        return False
    if not 0 < abs(local_size - icloud_size) <= MAX_RATING_SIZE_CHANGE:
        return False
    return read_exif_rating(logger, path) == rating

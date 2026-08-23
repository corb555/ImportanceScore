"""Find regions and categories in a structured build directory tree.

This module scans a build directory with the expected structure::

    build/
      logs/
      markers/
      <region1>/
        interim/
          <region1>_<category1>_...
          <region1>_<category2>_...
      <region2>/
        interim/
          <region2>_<category1>_...
          <region2>_<category3>_...

It returns all discovered region names and all unique category names found
within the ``interim`` folders for those regions.

Only files whose stem begins with the current region name are considered
valid for category extraction. The category is defined as token index 1 when
the filename stem is split on ``"_"``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence


DEFAULT_IGNORE_FOLDERS: tuple[str, ...] = ("logs", "markers")
INTERIM_DIR_NAME = "interim"
MIN_REQUIRED_TOKENS = 2
CATEGORY_TOKEN_INDEX = 1
REGION_TOKEN_INDEX = 0


@dataclass(frozen=True, slots=True)
class BuildScanResult:
    """Container for discovered regions and categories.

    Attributes:
        regions: Sorted list of discovered region directory names.
        categories: Sorted list of unique category names discovered across all
            scanned region interim folders.
    """

    regions: list[str]
    categories: list[str]


def find_regions_and_categories(
    build_dir: str | Path,
    ignore_folders: Sequence[str] | None = None,
) -> BuildScanResult:
    """Discover regions and global categories from a build directory tree.

    The function only inspects immediate child directories of ``build_dir`` to
    determine regions. For each discovered region, it scans the direct contents
    of ``build/<region>/interim``. A file contributes a category only when:

    1. Its stem split on ``"_"`` yields at least two tokens.
    2. Token 0 exactly matches the current region.
    3. Token 1 is used as the category.

    Args:
        build_dir: Path to the build directory to scan.
        ignore_folders: Directory names under ``build_dir`` that should not be
            treated as regions. If omitted, defaults to ``("logs", "markers")``.

    Returns:
        A :class:`BuildScanResult` containing sorted regions and sorted unique
        categories.

    Raises:
        FileNotFoundError: If ``build_dir`` does not exist.
        NotADirectoryError: If ``build_dir`` exists but is not a directory.
    """
    build_path = Path(build_dir)
    _validate_build_dir(build_path)

    ignored = set(ignore_folders or DEFAULT_IGNORE_FOLDERS)
    regions = _find_regions(build_path, ignored)
    categories = _find_categories(build_path, regions)

    return BuildScanResult(
        regions=sorted(regions),
        categories=sorted(categories),
    )


def _validate_build_dir(build_path: Path) -> None:
    """Validate that the build path exists and is a directory.

    Args:
        build_path: Path to the build directory.

    Raises:
        FileNotFoundError: If the path does not exist.
        NotADirectoryError: If the path exists but is not a directory.
    """
    if not build_path.exists():
        raise FileNotFoundError(f"Build directory does not exist: '{build_path}'.\nThere should be a 'build' directory and a 'config' directory")

    if not build_path.is_dir():
        raise NotADirectoryError(f"Build path is not a directory: {build_path}")


def _find_regions(build_path: Path, ignore_folders: set[str]) -> list[str]:
    """Return immediate child directories under build as region names.

    Args:
        build_path: Path to the build directory.
        ignore_folders: Directory names to exclude from region discovery.

    Returns:
        A list of discovered region names. Ordering is filesystem-dependent;
        callers should sort if deterministic output is required.
    """
    return [
        child.name
        for child in build_path.iterdir()
        if child.is_dir() and child.name not in ignore_folders
    ]


def _find_categories(build_path: Path, regions: Iterable[str]) -> set[str]:
    """Discover unique categories across all region interim directories.

    Args:
        build_path: Path to the build directory.
        regions: Region names to inspect.

    Returns:
        A set of unique category names.
    """
    categories: set[str] = set()

    for region in regions:
        interim_path = build_path / region / INTERIM_DIR_NAME
        if not interim_path.is_dir():
            continue

        for entry in interim_path.iterdir():
            if not entry.is_file():
                continue

            tokens = entry.stem.split("_")
            if len(tokens) < MIN_REQUIRED_TOKENS:
                continue

            if tokens[REGION_TOKEN_INDEX] != region:
                continue

            category = tokens[CATEGORY_TOKEN_INDEX].strip()
            if category:
                categories.add(category)

    return categories


__all__ = [
    "BuildScanResult",
    "DEFAULT_IGNORE_FOLDERS",
    "find_regions_and_categories",
]
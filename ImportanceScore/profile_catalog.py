"""Read LiteBuild profile names and expose segment-specific category choices.

LiteBuild owns profile discovery. This adapter only calls the supplied API and
uses ImportanceRank's existing naming resolver. It never parses the build YAML
or scans output directories.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from .file_resolver import ImportanceRankFileResolver, ProfileChoice


class ProfileCatalog:
    """Get category choices from LiteBuild's existing profile-list API.

    Args:
        resolver: Resolver configured with the segment fixed at startup.
        list_profiles: Zero-argument LiteBuild API returning profile names.
            Inject the real method (for example, controller.get_profile_list)
            rather than tying this utility to a particular LiteBuild class.
    """

    def __init__(
            self, resolver: ImportanceRankFileResolver,
            list_profiles: Callable[[], Iterable[str]], ) -> None:
        self._resolver = resolver
        self._list_profiles = list_profiles

    def refresh(self) -> tuple[ProfileChoice, ...]:
        """Read the current profile names and return alphabetized category choices."""
        return self._resolver.available_profiles(self._list_profiles())

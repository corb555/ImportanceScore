"""Resolve ImportanceRank profile names, configuration files, and CSV results.

This module is deliberately independent of Qt and LiteBuild execution. Pass
profile names retrieved from LiteBuild's profile-list API; never scan the build
folder to discover profiles. No method creates, modifies, or touches files.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .config_meta import ConfigMeta


@dataclass(frozen=True)
class ProfileChoice:
    """A category shown in the UI and its exact LiteBuild profile name."""

    category: str
    profile_name: str


@dataclass(frozen=True)
class ConfigFile:
    """The resolved YAML path and requirements for an editor tab."""

    meta: ConfigMeta
    path: Path

    @property
    def exists(self) -> bool:
        return self.path.is_file()


@dataclass(frozen=True)
class ResultFiles:
    """Paths used by the optional read-only results viewers."""

    features: Path
    score: Path
    explain: Path
    tiers: Path


@dataclass(frozen=True)
class ProfileFiles:
    """All file bindings for one selected category; paths may not yet exist."""

    profile: ProfileChoice
    configs: tuple[ConfigFile, ...]
    results: ResultFiles

    @property
    def missing_required_configs(self) -> tuple[ConfigFile, ...]:
        return tuple(item for item in self.configs if item.meta.mandatory and not item.exists)

    def config_for(self, suffix: str) -> ConfigFile:
        for item in self.configs:
            if item.meta.suffix == suffix:
                return item
        raise KeyError(f"Unknown configuration suffix: {suffix}")


class ImportanceRankFileResolver:
    """Centralize the project's stable segment/category naming conventions.

    Args:
        segment: Fixed at application startup (e.g. ``uswest``).
        config_dir: Directory resolved by LiteBuild for CONFIG_DIR.
        build_dir: Base build directory; defaults to ``build``.
        interim_dir_name: Directory below ``build/{segment}``.
        explain_suffix: PredictScores' secondary explanation CSV suffix. The
            legacy UI uses ``_score_explain.csv``; this is not the primary
            ``_score.csv`` declared as a LiteBuild OUTPUT.

    Relative directories are resolved against ``project_root`` so the app is
    independent of the process's current working directory.
    """

    def __init__(
            self, *, segment: str, config_dir: str | Path, project_root: str | Path = ".",
            build_dir: str | Path = "build", interim_dir_name: str = "interim",
            explain_suffix: str = "_score_explain.csv", ) -> None:
        self.segment = self._check_name(segment, "segment")
        root = Path(project_root).expanduser().resolve()
        self.project_root = root
        self.config_dir = self._resolve_dir(root, config_dir)
        self.build_dir = self._resolve_dir(root, build_dir)
        self.interim_dir_name = self._check_name(interim_dir_name, "interim directory")
        if not explain_suffix.startswith("_") or not explain_suffix.endswith(".csv") or any(
                separator in explain_suffix for separator in ("/", "\\")):
            raise ValueError("explain_suffix must be a filename suffix like '_score_explain.csv'")
        self.explain_suffix = explain_suffix

    @staticmethod
    def _resolve_dir(root: Path, directory: str | Path) -> Path:
        path = Path(directory).expanduser()
        return path.resolve() if path.is_absolute() else (root / path).resolve()

    @staticmethod
    def _check_name(name: str, label: str) -> str:
        if not isinstance(name, str) or not name or name.strip() != name or name in (".", ".."):
            raise ValueError(f"Invalid {label}: {name!r}")
        if any(c in name for c in ("/", "\\", "\x00")) or ".." in name:
            raise ValueError(f"Invalid {label}: {name!r}")
        return name

    def available_profiles(self, profile_names: Iterable[str]) -> tuple[ProfileChoice, ...]:
        """Filter LiteBuild's profile list for the startup segment.

        The profile convention is ``{segment}_{category}``. Preserve each exact
        name for BuildTab; do not regenerate it from the dropdown label.
        """
        prefix = f"{self.segment}_"
        choices: dict[str, ProfileChoice] = {}
        for profile in profile_names:
            if not isinstance(profile, str) or not profile.startswith(prefix):
                continue
            category = profile[len(prefix):]
            if not category:
                continue
            self._check_name(category, "category")
            choices[category] = ProfileChoice(category, profile)
        return tuple(
            sorted(choices.values(), key=lambda item: (item.category.casefold(), item.category)))

    def resolve(self, profile: ProfileChoice, meta: Iterable[ConfigMeta]) -> ProfileFiles:
        """Compute paths without reading, requiring, or creating any file."""
        if not isinstance(profile, ProfileChoice):
            raise TypeError("profile must be a ProfileChoice from available_profiles()")
        expected = f"{self.segment}_{profile.category}"
        if profile.profile_name != expected:
            raise ValueError(
                f"Profile {profile.profile_name!r} is not part of segment {self.segment!r}")
        category = self._check_name(profile.category, "category")
        configs: list[ConfigFile] = []
        seen: set[str] = set()
        for definition in meta:
            suffix = self._check_name(definition.suffix, "configuration suffix")
            if suffix in seen:
                raise ValueError(f"Duplicate configuration suffix: {suffix}")
            seen.add(suffix)
            configs.append(ConfigFile(definition, self.config_dir / f"{category}_{suffix}.yml"))

        stem = f"{self.segment}_{category}"
        interim = self.build_dir / self.segment / self.interim_dir_name
        results = ResultFiles(features=interim / f"{stem}_features.csv",
            score=interim / f"{stem}_score.csv", explain=interim / f"{stem}{self.explain_suffix}",
            tiers=interim / f"{stem}_tiers.csv", )
        return ProfileFiles(profile, tuple(configs), results)

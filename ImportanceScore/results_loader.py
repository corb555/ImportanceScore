"""Refresh ImportanceRank's existing CSV outputs without starting a build.

The filenames belong to ImportanceRank, while CSV parsing and rendering belong
in GeoFramework's DataFrameWidget. This module bridges those responsibilities
without importing pandas, Qt, or LiteBuild.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Protocol

from .file_resolver import ResultFiles


class CsvViewer(Protocol):
    """Minimal interface implemented by GeoFramework DataFrameWidget."""

    def load(
            self, path_or_df: str | Path, *, hide_columns: list[str] | None = None,
            float_precision: int = 4
            ) -> None: ...

    def clear(self) -> None: ...


class LoadStatus(str, Enum):
    LOADED = "loaded"
    MISSING = "missing"
    ERROR = "error"


@dataclass(frozen=True)
class ResultLoad:
    """Outcome for one viewer; suitable for a non-modal status display."""

    name: str
    path: Path
    status: LoadStatus
    error: str | None = None
    modified_at: datetime | None = None


@dataclass(frozen=True)
class ResultViewerBinding:
    """A viewer, result kind, and application-specific display preferences."""

    name: str
    viewer: CsvViewer
    hide_columns: tuple[str, ...] = ()
    float_precision: int = 1


class ResultsLoader:
    """Load existing explain and tiers tables, without invoking LiteBuild.

    The caller supplies viewers and the resolved result paths on category change
    or explicit refresh. Missing results are ordinary states, not exceptions.
    Each table loads independently, so one absent or broken file does not stop
    the other from displaying. The primary score CSV is intentionally excluded:
    it feeds the ranking/DB workflow, while explanations support model tuning.
    """

    def __init__(
            self, *, explain: ResultViewerBinding, tiers: ResultViewerBinding, ) -> None:
        if explain.name != "explain" or tiers.name != "tiers":
            raise ValueError("Bindings must be named 'explain' and 'tiers'")
        self._bindings = (explain, tiers)

    def refresh(self, files: ResultFiles) -> tuple[ResultLoad, ...]:
        """Reload both tables from disk, including results of earlier builds.

        The viewer is cleared before loading, so an unavailable new category
        never leaves rows from the previous category on screen.
        """
        results: list[ResultLoad] = []
        for binding in self._bindings:
            path = getattr(files, binding.name)
            binding.viewer.clear()
            if not path.is_file():
                results.append(ResultLoad(binding.name, path, LoadStatus.MISSING))
                continue
            try:
                binding.viewer.load(path, hide_columns=list(binding.hide_columns),
                    float_precision=binding.float_precision, )
            except Exception as exc:
                binding.viewer.clear()
                results.append(ResultLoad(binding.name, path, LoadStatus.ERROR, str(exc)))
            else:
                # Report the artifact timestamp, not the time this viewer refreshed.
                try:
                    modified_at = datetime.fromtimestamp(path.stat().st_mtime)
                except OSError as exc:
                    binding.viewer.clear()
                    results.append(ResultLoad(binding.name, path, LoadStatus.ERROR, str(exc)))
                else:
                    results.append(ResultLoad(binding.name, path, LoadStatus.LOADED,
                                              modified_at=modified_at))
        return tuple(results)

"""Declare ImportanceRank configuration editors and their display order.

The metadata is used for configuration resolution, validation, and UI tab
creation. Only category-specific YAML files appear here; the read-only Tier
Separation tab and the Lineage and Build tabs are registered by the main window.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class ConfigMeta:
    """Describe a category-specific YAML editor.

    Attributes:
        suffix: Configuration filename suffix and unique editor identifier.
        schema: Validator schema for the configuration file.
        mandatory: Whether the category must provide this file.
        icon: Optional icon name resolved by the shared framework.
    """

    suffix: str
    schema: Any
    mandatory: bool = False
    icon: str | None = None

    @property
    def title(self) -> str:
        """Human-readable tab label."""
        return "Extraction" if self.suffix == "omt" else self.suffix.replace("_", " ").title()


def make_config_meta(
        classification_schema: Any, model_schema: Any, tiers_schema: Any, text_weights_schema: Any,
        text_score_suffixes: Iterable[str] = ("name", "category"), *,
        omt_schema: Any, enrichment_schema: Any, ) -> tuple[
    ConfigMeta, ...]:
    """Build configuration metadata in the order tabs should appear.

    Text weight editors follow Features; Model and Tiers are last so their
    results are adjacent to Build. Non-configuration tabs are inserted by the
    main window. Mandatory files must exist but may contain empty weights.

    Args:
        classification_schema: Schema for feature selection.
        model_schema: Schema for score calculation.
        tiers_schema: Schema for tier classification.
        text_weights_schema: Shared schema for text weighting files.
        text_score_suffixes: Text score identifiers, in display order.
        omt_schema: Schema for source extraction.
        enrichment_schema: Schema for attribute enrichment.

    Returns:
        Immutable configuration metadata in UI display order.

    Raises:
        ValueError: If a text score name is invalid or duplicated.
    """
    configs = [ConfigMeta("omt", omt_schema, mandatory=True),
        ConfigMeta("enrichment", enrichment_schema, mandatory=True),
        ConfigMeta("features", classification_schema, mandatory=True), ]
    seen = {item.suffix for item in configs}
    for name in text_score_suffixes:
        name = name.strip()
        if not name or "/" in name or "\\" in name or name in (".", ".."):
            raise ValueError(f"Invalid text weight suffix: {name!r}")
        suffix = f"{name}_weights"
        if suffix in seen:
            raise ValueError(f"Duplicate configuration suffix: {suffix}")
        seen.add(suffix)
        configs.append(ConfigMeta(suffix, text_weights_schema, mandatory=(name == "item_name")))

    # The result-bearing editors are the last configuration tabs.
    configs.extend((
        ConfigMeta("model", model_schema, mandatory=True, icon="eye"),
        ConfigMeta("tiers", tiers_schema, mandatory=True, icon="eye"),
    ))
    return tuple(configs)

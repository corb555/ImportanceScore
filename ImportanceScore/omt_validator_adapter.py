"""GeoFramework-compatible adapter for the authoritative VectorLayers validator.

Keep all VectorLayers semantic rules in TileWorks.vector_layer_config.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from geo_framework.yaml_util.yaml_reader import (
    ConfigLoader, ConfigValidationError, ConfigValidationMessage,
)
from TileWorks.vector_layer_config import validate_document


_PATH_PART = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[(\d+)\]")


class OMTConfigLoader(ConfigLoader):
    """Use GeoFramework YAML parsing and authoritative VectorLayers semantics.

    The ``schema`` argument is accepted for compatibility with RankSettingsPanel,
    but intentionally not passed to Cerberus: VectorLayers has one schema owner.
    """

    def __init__(self, schema: dict[str, Any] | None = None) -> None:
        super().__init__(schema=None)

    def validate(
        self, config: dict[str, Any], *, config_path: Path | str | None = None,
        allow_unknown: bool = False, root_node: str | None = None,
        block_descriptor: str | None = None, normalize: bool = False,
    ) -> dict[str, Any]:
        validated = super().validate(
            config, config_path=config_path, allow_unknown=allow_unknown,
            root_node=root_node, block_descriptor=block_descriptor,
            normalize=normalize,
        )
        result = validate_document(validated)
        if result.valid:
            return validated

        path = Path(config_path) if config_path is not None else None
        messages = []
        for diagnostic in result.diagnostics:
            if diagnostic.severity != "ERROR":
                continue
            parts = [part1 or part2 for part1, part2 in _PATH_PART.findall(diagnostic.path)]
            line, column, source = self._source_location(config, parts, config_path=path)
            messages.append(ConfigValidationMessage(
                section=parts[0] if parts else "Extraction",
                message=diagnostic.message,
                location=diagnostic.path,
                line=diagnostic.line or line,
                column=diagnostic.column or column,
                config_path=source or path,
            ))

        raise ConfigValidationError(
            "The VectorLayers configuration contains semantic validation errors.",
            config_path=path,
            validation_messages=messages,
        )

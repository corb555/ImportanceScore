"""Generate deterministic numeric text enrichment CSVs from configured fields."""
import argparse
import logging
from pathlib import Path

import pandas as pd

from ImportanceScore.text_weight_score import apply_text_weights, read_text_score_config

LOGGER = logging.getLogger(__name__)


def read_validated_csv(path: Path, *, required_columns, **read_csv_kwargs) -> pd.DataFrame:
    """Read a CSV with distinct file, header, and column diagnostics.

    A header-only CSV is structurally valid; the caller decides whether zero
    data rows are acceptable. Does not alter the input or create missing fields.
    """
    try:
        size = path.stat().st_size
    except FileNotFoundError as exc:
        raise ValueError(f"Input CSV does not exist: {path}") from exc
    except OSError as exc:
        raise ValueError(f"Cannot access input CSV {path}: {exc}") from exc

    if size == 0:
        raise ValueError(f"Input CSV is empty (0 bytes): {path}. Expected a header row.")

    try:
        dataframe = pd.read_csv(path, **read_csv_kwargs)
    except pd.errors.EmptyDataError as exc:
        raise ValueError(f"Input CSV has no readable header (blank or whitespace-only): {path}") from exc
    except pd.errors.ParserError as exc:
        raise ValueError(f"Input CSV cannot be parsed: {path}: {exc}") from exc
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Cannot read input CSV {path}: {exc}") from exc

    missing = [column for column in dict.fromkeys(required_columns)
               if column not in dataframe.columns]
    if missing:
        raise ValueError(
            f"{path.name} is missing column(s) {missing}. "
            f"Available columns: {list(dataframe.columns)}"
        )
    return dataframe

def score_features(input_path: Path, weights_path: Path, id_column: str,
                   output_path: Path) -> pd.DataFrame:
    """Write an enrichment CSV using column mappings and rules in weights YAML."""
    if not id_column or not id_column.strip():
        raise ValueError("--id-column must be a nonempty column name")

    source_column, score_column, contains_rules, match_rules = read_text_score_config(weights_path)
    if len({id_column, source_column, score_column}) != 3:
        raise ValueError("TextScore ID, source, and output columns must be distinct")

    features = read_validated_csv(
        input_path, required_columns=(id_column, source_column),
        dtype={id_column: str},
    )

    ids = features[id_column]
    if ids.isna().any() or ids.astype(str).str.strip().eq("").any() or ids.duplicated().any():
        raise ValueError(f"TextScore requires unique, nonempty IDs in {id_column!r}: {input_path}")

    apply_text_weights(features, source_column=source_column,
                       score_column=score_column, weights_file=weights_path,
                       rules=(contains_rules, match_rules))
    output = features[[id_column, source_column, score_column]].copy()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(output_path, index=False)
    LOGGER.debug("TextScore wrote %d rows to %s", len(output), output_path)
    return output


def main() -> None:
    """Run text score from explicit  file arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--id-column", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(message)s")
    try:
        score_features(args.input, args.weights, args.id_column, args.output)
    except (ValueError, FileNotFoundError, KeyError) as exc:
        parser.exit(1, f"❌ ERROR  {exc}\n")


if __name__ == "__main__":
    main()

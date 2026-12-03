# text_weight_scoring.py

"""
This module converts explicit text rules into numeric columns.
Apply deterministic, configuration-driven weights to text fields.

This module implements a rule-based text scorer. It is intended for cases where
specific names, phrases, or textual patterns should contribute a known, explicit
weight to a feature score.

This is deliberately different from statistical text-scoring methods such as
TF-IDF or learned text models:

- Text weights are authored explicitly in YAML. A phrase has the weight configured
  for it; there is no training step and no learned vocabulary.
- Matching is deterministic and directly explainable. A score can be traced back
  to the exact configured phrase or exact-match rule that produced it.
- The scorer is useful for domain rules, overrides, suppressions, and known
  high-value or low-value terms where the desired effect is known in advance.

The public entry point is ``apply_text_weights``. It reads an explicitly supplied
weights file and writes one configured numeric score column into the DataFrame.

Rule behavior is  simple:

1. punctuation-only ``contains`` rules are handled with regular expressions;
2. full-string ``match`` rules act as explicit exact-match overrides;
3. remaining ``contains`` rules use FlashText and contribute the longest matching
   configured phrase.

"""

from pathlib import Path
import re
import string
from typing import Dict, Tuple, Any
import unicodedata

from flashtext import KeywordProcessor
from ImportanceScore.manifest import Manifest
import pandas as pd


def normalize_text(text: str) -> str:
    """
    Normalize text into the canonical form used by rule matching.

    Unicode is normalized with NFKC and text is lowercased so configuration rules
    and source values can be matched consistently. Non-string values are treated
    as empty text.

    This is intentionally lightweight normalization. It does not tokenize, stem,
    remove stop words, or otherwise perform statistical NLP preprocessing.
    """
    if not isinstance(text, str):
        return ''
    return unicodedata.normalize('NFKC', text).lower()


class _TextScorer:
    """
    Evaluate configured ``contains`` phrases against one normalized text value.

    ``_TextScorer`` is the FlashText-backed portion of the rule engine. It is not
    a learned scorer: the supplied dictionary maps each phrase directly to its
    configured numeric weight.

    When multiple configured phrases are found, the longest matching phrase wins.
    This allows a more specific rule such as ``"mountain range"`` to take
    precedence over a shorter overlapping rule such as ``"range"``.

    Punctuation-only rules are handled separately by ``apply_text_weights`` because
    FlashText is optimized for word-like keyword matching.
    """

    def __init__(self, phrases_with_scores: Dict[str, int]):
        """
        Build a matcher from normalized phrase-to-weight mappings.

        Args:
            phrases_with_scores: Explicit rules. Keys are phrases to match and
                values are the numeric weights returned when those phrases win.
        """
        self.keyword_processor = KeywordProcessor(case_sensitive=True)

        # Standard non-word chars are fine now
        self.keyword_processor.non_word_characters = set(string.punctuation)

        for phrase, score in phrases_with_scores.items():
            self.keyword_processor.add_keyword(phrase, score)

    def __call__(self, text: str) -> int:
        """
        Return the weight of the longest configured phrase found in ``text``.

        Returns zero when no configured phrase matches.
        """
        if not text:
            return 0
        found_keywords = self.keyword_processor.extract_keywords(text, span_info=True)
        if not found_keywords:
            return 0
        # Longest match logic
        best_match = max(found_keywords, key=lambda item: (item[2] - item[1]))
        return best_match[0]


def apply_text_weights(
        df: pd.DataFrame, *, source_column: str, score_column: str,
        weights_file: Path, verbose: bool = True,
        rules: Tuple[Dict[str, int], Dict[str, int]] | None = None
) -> None:
    """Score a source text column using an explicitly declared weights file.

    Modifies ``df`` in place. The rule precedence matches the original scorer.
    A missing source or invalid weights file raises a contextual exception.
    """
    if source_column not in df.columns:
        raise ValueError(
            f"TextScore input is missing source column {source_column!r}. "
            f"Available columns: {list(df.columns)}")
    if score_column in df.columns:
        raise ValueError(f"TextScore output column {score_column!r} already exists")

    weights_file = Path(weights_file)
    log_msg(verbose, f"Applying text weights from: {weights_file}")
    contains_phrases, match_phrases = rules if rules is not None else read_text_weights_config(weights_file)
    contains_phrases = contains_phrases.copy()  # Punctuation rules are removed locally.
    df[score_column] = 0
    normalized_text_series = df[source_column].fillna('').apply(normalize_text)

    # STAGE 0: punctuation-only rules add to the score.
    punct_phrases = {p: w for p, w in contains_phrases.items()
                     if not any(c.isalnum() for c in p)}
    for symbol, weight in punct_phrases.items():
        mask = normalized_text_series.str.contains(re.escape(symbol), regex=True)
        df.loc[mask, score_column] += weight
        log_msg(verbose, f"   - Regex matched {symbol!r} in {mask.sum()} rows.")
    for symbol in punct_phrases:
        del contains_phrases[symbol]

    # STAGE 1: exact rules overwrite punctuation contributions.
    if match_phrases:
        normalized_match = {normalize_text(p): w for p, w in match_phrases.items()}
        for phrase, weight in normalized_match.items():
            mask = normalized_text_series == phrase
            df.loc[mask, score_column] = weight

    # STAGE 2: longest FlashText phrase adds its weight (existing behavior).
    if contains_phrases:
        normalized_contains = {normalize_text(p): w for p, w in contains_phrases.items()}
        scorer = _TextScorer(normalized_contains)
        df[score_column] += normalized_text_series.apply(scorer)

    matches = (df[score_column] != 0).sum()
    log_msg(verbose, f"  ✅ Assigned text weights to {score_column!r} for {matches} rows.")


def read_text_score_config(path: Path) -> tuple[str, str, Dict[str, int], Dict[str, int]]:
    """
    Load column mapping and validated text-weight rules from one YAML file.

    The YAML config contains weighted tiers with optional ``contains`` and ``match``
    phrase lists. This function flattens those tiers into two direct rule mappings:

    - ``contains_phrases``: phrase -> configured weight
    - ``match_phrases``: exact full-string phrase -> configured weight

    No corpus statistics, TF-IDF calculation, or model training occurs here.

    Args:
        path: YAML configuration file to load.

    Returns:
        ``(source_column, output_column, contains_phrases, match_phrases)``.

    Raises:
        FileNotFoundError: If the configuration file does not exist.
        ValueError: If the file cannot be parsed, fails schema validation, or
            contains malformed rule entries.
    """
    try:
        manifest = Manifest()
        config = manifest.load_config(path, text_weights_schema, root_node="text_weights",
                                      block_descriptor="description")
    except FileNotFoundError:
        # Re-raise the exception to be caught by the calling function.
        # This makes the error fatal.
        raise FileNotFoundError(f"Text weight config not found at '{path}'")
    except Exception as e:
        # Wrap other potential parsing errors in a ValueError for clarity.
        raise ValueError(f"Could not read or parse config '{path}':\n  {e}")

    columns = config["columns"]
    source_column = columns["source"]
    output_column = columns["output"]
    if not source_column.strip() or not output_column.strip():
        raise ValueError(f"Column names must not be blank in {path}")
    if source_column == output_column:
        raise ValueError(f"Source and output columns must differ in {path}")

    contains_phrases: Dict[str, int] = {}
    match_phrases: Dict[str, int] = {}

    for tier in config.get("text_weights", []):
        weight = tier.get("weight")
        if weight is None:
            continue

        for phrase in tier.get("contains", []):
            if phrase:
                contains_phrases[phrase] = weight

        for phrase in tier.get("match", []):
            if phrase:
                match_phrases[phrase] = weight

    if config["text_weights"] and not contains_phrases and not match_phrases:
        raise ValueError(f"Nonempty text_weights has no usable phrases in {path}")

    return source_column, output_column, contains_phrases, match_phrases


def read_text_weights_config(path: Path) -> Tuple[Dict[str, int], Dict[str, int]]:
    """Return just the rule mappings from a validated weights configuration."""
    _, _, contains_phrases, match_phrases = read_text_score_config(path)
    return contains_phrases, match_phrases


def log_msg(verbose: bool, msg: str) -> None:
    """Print ``msg`` only when verbose diagnostics are enabled."""
    if verbose:
        print(msg)


# The schema defining the structure of the YAML configuration file.
text_weights_schema = {
    "columns": {
        "type": "dict", "required": True,
        "schema": {
            "source": {"type": "string", "required": True, "empty": False},
            "output": {"type": "string", "required": True, "empty": False},
        },
    },
    "text_weights": {
        "type": "list", "required": True, "schema": {
            "type": "dict", "schema": {
                "weight": {"type": "integer", "required": True},
                "description": {"type": "string", "required": True, "empty": False}, "contains": {
                    "type": "list", "required": False, "schema": {"type": "string", "empty": False}
                }, "match": {
                    "type": "list", "required": False, "schema": {"type": "string", "empty": False}
                },
            },
        },
    }
}

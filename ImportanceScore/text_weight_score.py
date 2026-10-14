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

The public entry point is ``apply_text_weights``. For each configured source text
column it loads ``<category>_<column>_weights.yml``, evaluates the column against
``match`` and ``contains`` rules, and writes a sibling ``<column>_score`` column
into the provided DataFrame.

Rule behavior is  simple:

1. punctuation-only ``contains`` rules are handled with regular expressions;
2. full-string ``match`` rules act as explicit exact-match overrides;
3. remaining ``contains`` rules use FlashText and contribute the longest matching
   configured phrase.

"""

from pathlib import Path
import re
import string
import sys
from typing import Dict, List, Tuple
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
        df: pd.DataFrame, text_weight_columns: List[str], category: str, config_dir: str = "config",
        verbose: bool = True, *, source_config_path: Path | None = None
) -> None:
    """
    Apply explicit text-weight rules to one or more DataFrame columns in place.

    For each source column in ``text_weight_columns``, this function loads:

        ``<config_dir>/<category>_<column>_weights.yml``

    and creates a numeric sibling column named ``<column>_score``.

    This is a deterministic rule engine, not a corpus-based scorer such as TF-IDF.
    The resulting values come directly from user-authored YAML weights. Use this
    routine when particular phrases should have known domain-specific effects,
    including boosts, suppressions, or exact-name overrides. Use a learned text
    scorer when the goal is to infer useful term weights statistically from a
    training corpus.

    Matching stages:

    1. Punctuation-only ``contains`` rules are matched with regex and accumulated.
    2. Full-string ``match`` rules set an exact override score.
    3. Word-like ``contains`` rules are matched with FlashText; the longest match
       contributes its configured weight.

    Args:
        df: DataFrame to modify. Source text columns are read and score columns are
            added directly to this object.
        text_weight_columns: Names of text columns to score independently.
        category: Domain/category prefix used to select each YAML rule file.
        config_dir: Directory containing text-weight YAML files.
        verbose: When true, print rule-file and match diagnostics.
        source_config_path: Root model YAML specifying ``text_weight_columns``.
            Used for actionable diagnostics; not required for scoring.

    Returns:
        None. ``df`` is modified in place.

    Notes:
        Every configured source column must exist. Missing sources raise ValueError
        before any score columns are changed. Existing score columns are deliberately
        recalculated; missing or malformed rule files remain fatal.
    """
    missing_sources = list(dict.fromkeys(
        col for col in text_weight_columns if col not in df.columns
    ))
    if missing_sources:
        source = (str(source_config_path) if source_config_path is not None
                  else "the model YAML configuration (path unavailable)")
        raise ValueError(
            "Text weighting requires source column(s) missing from the input data: "
            f"{', '.join(repr(col) for col in missing_sources)}.\n"
            f"  Configured by: {source}\n"
            "  Setting: text_weight_columns\n"
            f"  Available columns: {', '.join(map(str, df.columns))}\n"
            "  To fix: Correct text_weight_columns or the upstream features CSV."
        )

    for col in text_weight_columns:
        config_path = Path(config_dir) / f"{category}_{col}_weights.yml"
        log_msg(verbose, f" ➡️ Applying text weights from: {config_path}")

        try:
            contains_phrases, match_phrases = read_text_weights_config(config_path)
        except FileNotFoundError:
            source = (str(source_config_path) if source_config_path is not None
                      else "the model YAML configuration (path unavailable)")
            log_msg(True,
                    "\n❌ FATAL ERROR: Missing text-weight configuration\n"
                    f"  Missing file: {config_path}\n"
                    f"  Configured by: {source}\n"
                    f"  Setting: text_weight_columns (entry: {col!r})\n"
                    f"  Category: {category}\n"
                    "  To fix: Check the column name in text_weight_columns in the model\n"
                    "          YAML. If it is correct, create the missing weights file\n"
                    "          using the expected <category>_<column>_weights.yml name.\n")
            sys.exit(1)
        except ValueError as exc:
            source = (str(source_config_path) if source_config_path is not None
                      else "the model YAML configuration (path unavailable)")
            log_msg(True,
                    f"\n❌ FATAL ERROR: Invalid text-weight configuration: {exc}\n"
                    f"  Weights file: {config_path}\n"
                    f"  Referenced by: {source}\n"
                    f"  Setting: text_weight_columns (entry: {col!r})\n"
                    "  To fix: Correct the weights YAML file or its reference in the\n"
                    "          model configuration.\n")
            sys.exit(1)

        score_col = f"{col}_score"

        df[score_col] = 0

        # Normalize once
        normalized_text_series = df[col].fillna('').apply(normalize_text)

        # --- STAGE 0: Punctuation / Non-Alphanumeric (Regex) ---
        # Identify "contains" rules that have NO alphanumeric characters (e.g. "(" or "-")
        # FlashText is bad at these, so we use Pandas str.contains
        punct_phrases = {p: w for p, w in contains_phrases.items() if
                         not any(c.isalnum() for c in p)}

        if punct_phrases:
            for symbol, weight in punct_phrases.items():
                # We search on the NORMALIZED text to match the config keys
                mask = normalized_text_series.str.contains(re.escape(symbol), regex=True)
                df.loc[mask, score_col] += weight
                log_msg(verbose, f"   - Regex matched '{symbol}' in {mask.sum()} rows.")

            # Remove them from FlashText dict to prevent double processing/errors
            for symbol in punct_phrases:
                del contains_phrases[symbol]

        # --- STAGE 1: Exact Match (Highest Precedence) ---
        if match_phrases:
            normalized_match = {normalize_text(p): w for p, w in match_phrases.items()}
            for phrase, weight in normalized_match.items():
                # Note: This overwrites previous scores (like regex) if an exact match is found.
                # This logic assumes Exact Match is the final authority.
                mask = (normalized_text_series == phrase)
                df.loc[mask, score_col] = weight

        # --- STAGE 2: Contains (FlashText) ---
        if contains_phrases:
            normalized_contains = {normalize_text(p): w for p, w in contains_phrases.items()}

            # Only process rows that haven't been finalized by Exact Match
            # (We DO add to rows that only had Regex hits, unless Exact matched them too)
            # Logic: If current score is 0 OR it came from Stage 0, we can add FlashText score?
            # Current logic: If Exact Match hit, we are done. If not, we add FlashText.
            # But wait: FlashText replaces 0. It doesn't ADD to Stage 0.

            # We want FlashText to ADD to whatever is there (e.g. Regex score)
            # UNLESS Exact Match already set a score.
            # Actually, standard behavior is usually additive for "contains".

            scorer = _TextScorer(normalized_contains)
            contains_scores = normalized_text_series.apply(scorer)

            # Add FlashText scores to existing scores (which might include Stage 0 regex results)
            df[score_col] += contains_scores

        matches = (df[score_col] != 0).sum()
        log_msg(verbose, f"  ✅ Assigned text weights to '{score_col}' for {matches} rows.")


def read_text_weights_config(path: Path) -> Tuple[Dict[str, int], Dict[str, int]]:
    """
    Load and validate one declarative text-weight rule file.

    The YAML config contains weighted tiers with optional ``contains`` and ``match``
    phrase lists. This function flattens those tiers into two direct rule mappings:

    - ``contains_phrases``: phrase -> configured weight
    - ``match_phrases``: exact full-string phrase -> configured weight

    No corpus statistics, TF-IDF calculation, or model training occurs here.

    Args:
        path: YAML configuration file to load.

    Returns:
        ``(contains_phrases, match_phrases)``.

    Raises:
        FileNotFoundError: If the configuration file does not exist.
        ValueError: If the file cannot be parsed, fails schema validation, or
            defines no usable ``contains`` or ``match`` phrases.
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

    if not contains_phrases and not match_phrases:
        # This should also be a fatal error, as an empty config is a mistake.
        raise ValueError(f"No phrases defined in 'contains' or 'match' blocks in {path}")

    return contains_phrases, match_phrases


def log_msg(verbose: bool, msg: str) -> None:
    """Print ``msg`` only when verbose diagnostics are enabled."""
    if verbose:
        print(msg)


# The schema defining the structure of the YAML configuration file.
text_weights_schema = {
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

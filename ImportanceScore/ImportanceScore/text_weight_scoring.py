# text_weight_scoring.py

from pathlib import Path
import string
import sys
from typing import Dict, List, Tuple
import unicodedata


from flashtext import KeywordProcessor
import pandas as pd

from ImportanceScore.manifest import Manifest

def normalize_text(text: str) -> str:
    """
    Performs robust Unicode normalization and lowercasing on a string.
    This ensures that text with special characters and diacritics is handled
    consistently for matching.
    """
    if not isinstance(text, str):
        return ''
    # NFKC normalization is a standard, robust method for preparing text for matching.
    # It handles diacritics and converts to a canonical lowercase form.
    return unicodedata.normalize('NFKC', text).lower()

class _TextScorer:
    """
    A high-performance text scorer for 'contains' substring matching,
    powered by the flashtext library.
    """
    def __init__(self, phrases_with_scores: Dict[str, int]):
        """
        Initializes the scorer with a dictionary of phrases and their scores.

        Args:
            phrases_with_scores (Dict[str, int]): A dictionary where keys are
                the phrases to search for (already normalized) and values are
                the scores to return upon match.
        """
        self.keyword_processor = KeywordProcessor(case_sensitive=True)

        # Customize non-word characters for better matching of phrases.
        custom_non_word_chars = set(string.punctuation)
        if '-' in custom_non_word_chars: custom_non_word_chars.remove('-')
        if "'" in custom_non_word_chars: custom_non_word_chars.remove("'")
        self.keyword_processor.non_word_characters = custom_non_word_chars

        for phrase, score in phrases_with_scores.items():
            self.keyword_processor.add_keyword(phrase, score)

    def __call__(self, text: str) -> int:
        """
        Finds keywords in the given text and returns the score of the
        longest matching keyword found.

        Args:
            text (str): The text to search within (should be pre-normalized).

        Returns:
            int: The score of the best (longest) match, or 0 if no match is found.
        """
        if not text:
            return 0

        # Find all keywords. The payload is the score itself.
        found_keywords = self.keyword_processor.extract_keywords(text, span_info=True)
        if not found_keywords:
            return 0

        # LONGEST_MATCH logic: find the keyword with the longest string length
        # This prevents a short phrase like "Park" from matching in "National Park"
        # if "National Park" is also a keyword.
        best_match = max(found_keywords, key=lambda item: (item[2] - item[1]))
        return best_match[0] # The payload (score) is the first item in the tuple


def apply_text_weights(
        df: pd.DataFrame, text_weight_columns: List[str], category: str,
        config_dir: str = "config", verbose: bool = True
) -> None:
    """
    Applies text-based weight scores using a high-performance hybrid approach.

    This function processes specified text columns in a DataFrame, applying
    scores based on 'match' and 'contains' rules from a YAML config. It is
    optimized for large datasets and handles special characters via Unicode
    normalization.
    """
    for col in text_weight_columns:
        config_path = Path(config_dir) / f"{category}_{col}_weights.yml"
        log_msg(verbose, f" ➡️ Applying text weights from: {config_path}")

        try:
            contains_phrases, match_phrases = read_text_weights_config(config_path)
        except (FileNotFoundError, ValueError) as e:
            # Print the error and exit the entire script.
            log_msg(True, f"\n   ❌ FATAL ERROR: {e}\n")
            sys.exit(1)

        score_col = f"{col}_score"

        if col not in df.columns:
            df[score_col] = 0
            log_msg(True, f"   Column '{col}' not found. Creating empty score column '{score_col}'.")
            continue

        df[score_col] = 0

        # Normalize the entire text column once for efficiency.
        normalized_text_series = df[col].fillna('').apply(normalize_text)

        # --- STAGE 1: Apply match matches first (highest precedence) ---
        if match_phrases:
            normalized_match = {normalize_text(p): w for p, w in match_phrases.items()}
            for phrase, weight in normalized_match.items():
                mask = (normalized_text_series == phrase)
                df.loc[mask, score_col] = weight

        # --- STAGE 2: Apply CONTAINS matches to remaining rows ---
        if contains_phrases:
            normalized_contains = {normalize_text(p): w for p, w in contains_phrases.items()}

            # Create a mask for rows that have NOT yet received an match score.
            unscored_mask = (df[score_col] == 0)

            # Only process the subset of the DataFrame that needs it.
            unscored_series = normalized_text_series[unscored_mask]

            if not unscored_series.empty:
                scorer = _TextScorer(normalized_contains)
                # Apply the fast scorer to the unscored (and normalized) rows.
                contains_scores = unscored_series.apply(scorer)
                # Assign the results back to the main DataFrame.
                df.loc[unscored_mask, score_col] = contains_scores

        matches = (df[score_col] != 0).sum()
        log_msg(verbose, f"  ✅ Assigned text weights to '{score_col}' for {matches} rows.")

def read_text_weights_config(path: Path) -> Tuple[Dict[str, int], Dict[str, int]]:
    """
    Reads a text weights YAML config file with 'contains' and 'match' keys.

    Args:
        path (Path): The path to the YAML configuration file.

    Returns:
        A tuple containing two dictionaries:
        - (contains_phrases: {phrase: weight})
        - (match_phrases: {phrase: weight})

    Raises:
        FileNotFoundError: If the specified configuration file does not exist.
        ValueError: If the configuration file is empty or malformed.
    """
    try:
        manifest = Manifest()
        config = manifest.load_config(
            path, text_weights_schema, root_node="text_weights", block_descriptor="description"
        )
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
    if verbose:
        print(msg)


# The schema defining the structure of the YAML configuration file.
text_weights_schema = {
    "text_weights": {
        "type": "list",
        "required": True,
        "schema": {
            "type": "dict",
            "schema": {
                "weight": {"type": "integer", "required": True},
                "description": {"type": "string", "required": True, "empty": False},
                "contains": {
                    "type": "list", "required": False,
                    "schema": {"type": "string", "empty": False}
                },
                "match": {
                    "type": "list", "required": False,
                    "schema": {"type": "string", "empty": False}
                },
            },
        },
    }
}
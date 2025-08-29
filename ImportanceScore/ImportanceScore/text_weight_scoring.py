# text_weight_scoring.py

from pathlib import Path
import string
import sys
from typing import Dict, List, Literal, Tuple

from flashtext import KeywordProcessor
import pandas as pd

from ImportanceScore.manifest import Manifest


class _TextScorer:
    def __init__(
            self, phrases_with_scores: Dict[str, int],
            strategy: Literal['CUMULATIVE', 'HIGHEST', 'LONGEST_MATCH']
    ):
        self.strategy = strategy
        self.keyword_processor = KeywordProcessor(case_sensitive=False)
        custom_non_word_chars = set(string.punctuation)
        if '-' in custom_non_word_chars: custom_non_word_chars.remove('-')
        if "'" in custom_non_word_chars: custom_non_word_chars.remove("'")
        self.keyword_processor.non_word_characters = custom_non_word_chars
        for phrase, score in phrases_with_scores.items():
            self.keyword_processor.add_keyword(phrase, (phrase, score))

    def __call__(self, text: str) -> int:
        if not isinstance(text, str): return 0
        found_keywords = self.keyword_processor.extract_keywords(text)
        if not found_keywords: return 0
        if self.strategy == 'CUMULATIVE': return sum(score for _, score in found_keywords)
        if self.strategy == 'HIGHEST': return max(score for _, score in found_keywords)
        if self.strategy == 'LONGEST_MATCH':
            longest_match = max(found_keywords, key=lambda item: len(item[0]))
            return longest_match[1]
        return 0


def apply_text_weights(
        df: pd.DataFrame, text_weight_columns: List[str], category: str,
        config_dir: str = "config",
        strategy: Literal['CUMULATIVE', 'HIGHEST', 'LONGEST_MATCH'] = 'CUMULATIVE',
        verbose: bool = True
) -> None:
    """
    Applies text-based weight scores to specified columns.
    ... (docstring remains the same) ...
    """

    for col in text_weight_columns:
        config_path = Path(config_dir) / f"{category}_{col}_text_weights.yml"
        log_msg(verbose, f" ➡️ Text weight config: {config_path}")

        # ---  Read both phrases and special scores ---
        phrases_with_scores, special_scores = read_text_weights_config(config_path, verbose=verbose)
        score_col = f"{col}_score"

        if col not in df.columns:
            df[score_col] = 0
            log_msg(True, f"  ⚠️ Warning: Column '{col}' not found. Assigned default score of 0.")
            continue

        # --- Apply phrase scores and special scores ---
        # 1. Calculate phrase-based scores for all rows.
        #    The _TextScorer handles non-string/empty values by returning 0.
        if phrases_with_scores:
            scorer = _TextScorer(phrases_with_scores, strategy)
            phrase_scores = df[col].apply(scorer)
        else:
            phrase_scores = 0  # No phrases, so all phrase scores are 0

        # 2. Get the score for empty values, defaulting to 0 if not specified.
        on_empty_score = special_scores.get('on_empty', 0)

        # 3. Create the final score column.
        #    - If a row's value is null/empty, use `on_empty_score`.
        #    - Otherwise, use the calculated `phrase_scores`.
        is_empty_mask = pd.isnull(df[col]) | (df[col] == '')
        df[score_col] = phrase_scores.where(~is_empty_mask, on_empty_score)

        matches = (df[score_col] != 0).sum()
        log_msg(verbose, f"  ✅  Assigned text weights to '{score_col}' for {matches} rows.")


def read_text_weights_config(path: Path, verbose: bool = False) -> Tuple[
    Dict[str, int], Dict[str, int]]:
    """
    Reads a YAML config file for text weights.

    Returns:
        A tuple containing:
        - A dictionary mapping lowercase phrases to their weights.
        - A dictionary of special scores (e.g., {'on_empty': -50}).
    """
    try:
        manifest = Manifest()
        print(f"load text weights config {path}")
        config = manifest.load_config(
            path, text_weights_schema, root_node="text_weights", block_descriptor="description"
        )
    except FileNotFoundError:
        log_msg(verbose, f"⚠️ Warning: Text weight config not found at '{path}', skipping.")
        sys.exit(1)
    except   Exception as e:
        log_msg(True, f"  ⚠️ Warning: Could not read or parse config: '{path}':\n  {e}")
        sys.exit(1)

    # --- Extract both sections from the config ---
    flattened_phrases: Dict[str, int] = {}
    special_scores: Dict[str, int] = config.get("special_scores", {})

    if "text_weights" in config:
        for tier in config.get("text_weights", []):
            weight = tier.get("weight")
            phrases = tier.get("phrases")
            if weight is not None and phrases:
                for phrase in phrases:
                    if phrase:  # Ensure phrase is not null
                        flattened_phrases[phrase.lower()] = weight

    return flattened_phrases, special_scores


def log_msg(verbose: bool, msg: str) -> None:
    if verbose: print(msg)


# --- Updated schema to include the optional 'special_scores' section ---
text_weights_schema = {
    "special_scores": {
        "type": "dict", "required": False, "schema": {
            "on_empty": {"type": "integer", "required": False}
        }
    }, "text_weights": {
        "type": "list", "required": False,
        # Make this optional in case a user ONLY wants special scores
        "schema": {
            "type": "dict", "schema": {
                "weight": {"type": "integer", "required": True},
                "description": {"type": "string", "required": True, "empty": False}, "phrases": {
                    "type": "list", "required": True,
                    "schema": {"type": "string", "empty": False, "nullable": False},
                },
            },
        },
    }
}

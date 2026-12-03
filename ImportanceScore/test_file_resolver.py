"""Run with: python -m unittest discover -s importance_rank_greenfield -p 'test_*.py'."""
from pathlib import Path
import tempfile
import unittest

from importance_rank_greenfield import ImportanceRankFileResolver, make_config_meta


class FileResolverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.resolver = ImportanceRankFileResolver(segment="uswest", project_root=self.root,
                                                   config_dir="config")
        self.meta = make_config_meta("features_schema", "model_schema", "tiers_schema",
                                     "weights_schema")

    def test_profile_filter_and_order(self):
        choices = self.resolver.available_profiles(
            ["useast_peaks", "uswest_geysers", "uswest_peaks", "uswest_fault", "uswest_"])
        self.assertEqual([p.category for p in choices], ["fault", "geysers", "peaks"])

    def test_required_and_optional(self):
        required = {m.suffix for m in self.meta if m.mandatory}
        self.assertEqual(required, {"features", "model", "tiers", "item_name_weights"})
        self.assertFalse(next(m for m in self.meta if m.suffix == "sub_category_weights").mandatory)

    def test_paths_and_missing_detection(self):
        profile = self.resolver.available_profiles(["uswest_peaks"])[0]
        files = self.resolver.resolve(profile, self.meta)
        self.assertEqual(files.config_for("features").path, self.root / "config/peaks_features.yml")
        self.assertEqual(files.results.score,
                         self.root / "build/uswest/interim/uswest_peaks_score.csv")
        self.assertEqual(files.results.explain,
                         self.root / "build/uswest/interim/uswest_peaks_score_explain.csv")
        self.assertEqual(len(files.missing_required_configs), 4)
        config = files.config_for("features").path
        config.parent.mkdir(parents=True)
        config.write_text("x: 1\n")
        self.assertEqual(len(files.missing_required_configs), 3)
        self.assertFalse(files.results.tiers.exists())

    def test_no_files_created(self):
        profile = self.resolver.available_profiles(["uswest_peaks"])[0]
        self.resolver.resolve(profile, self.meta)
        self.assertFalse((self.root / "config").exists())
        self.assertFalse((self.root / "build").exists())

    def test_duplicate_suffix_rejected(self):
        with self.assertRaises(ValueError):
            make_config_meta(None, None, None, None, ["item_name", "item_name"])


if __name__ == "__main__":
    unittest.main()

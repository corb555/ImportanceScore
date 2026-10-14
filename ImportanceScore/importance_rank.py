"""Greenfield ImportanceRank application assembled from GeoFramework components.

The segment is fixed at startup; the category selector is derived from LiteBuild
profiles. Changing categories rebinds five independent YAML editors and reloads
existing explanation/rank CSVs without running a build. Builds always use the
shared GeoFramework BuildTab and a named LiteBuild profile.

No legacy ImportanceRank UI modules are imported or modified.
"""
from __future__ import annotations

import argparse
import sys

from ImportanceScore.app_main_rank import MainWindow
from PySide6.QtWidgets import (QApplication, )

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ImportanceRank — GeoFramework application")
    parser.add_argument("pipeline", nargs="?", default="config/BUILD_ranking.yml")
    parser.add_argument("--segment", required=True, help="Fixed segment (e.g. uswest)")
    parser.add_argument("--text-scores", nargs="*", default=["name", "category"])
    parser.add_argument("--project-root", default=".")
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    window = MainWindow(pipeline=args.pipeline, segment=args.segment,
        text_scores=tuple(args.text_scores), project_root=args.project_root, )
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

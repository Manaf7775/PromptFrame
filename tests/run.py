"""Automated tests.  studio test  = unit tests;  studio test --functional  also makes real media (about six minutes).

The unit tests need only Python, so they also run on a fresh clone and in GitHub Actions:  python tests/run.py --unit
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    args = sys.argv[1:]
    bad = [a for a in args if a not in ("--unit", "--functional")]
    if bad:
        sys.exit(f"unknown option {bad[0]}; use --unit or --functional")
    patterns = ["test_unit*.py"] if args != ["--functional"] else []
    if "--functional" in args:
        patterns.append("test_functional*.py")
    suite = unittest.TestSuite()
    for p in patterns:
        suite.addTests(unittest.TestLoader().discover(str(ROOT / "tests"), pattern=p, top_level_dir=str(ROOT / "tests")))
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if res.wasSuccessful() else 1)

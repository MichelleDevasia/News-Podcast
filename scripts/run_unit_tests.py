"""Run backend unit tests with outbound HTTP blocked. Provider responses must be mocked."""
from pathlib import Path
import sys
import unittest
import tempfile
from dataclasses import replace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(str(ROOT / "backend" / "tests"), top_level_dir=str(ROOT))
    from backend.app.services import episode_jobs
    with tempfile.TemporaryDirectory(prefix="news-offline-jobs-") as directory, \
         patch.object(episode_jobs,"settings",replace(episode_jobs.settings,artifact_directory=Path(directory))), \
         patch("requests.sessions.Session.request", side_effect=AssertionError("Live HTTP disabled in unit tests")):
        result = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)

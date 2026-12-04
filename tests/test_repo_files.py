"""요구 19: .env와 저장한 기록 파일은 Git에 올리지 않는다."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import server

ROOT = Path(__file__).resolve().parents[1]


class GitIgnoreTest(unittest.TestCase):
    def test_env_and_data_are_ignored(self):
        text = (ROOT / ".gitignore").read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]
        self.assertIn(".env", lines)
        self.assertIn("data/", lines)


class DefaultDataPathTest(unittest.TestCase):
    def test_main_saves_under_data(self):
        """main()을 가짜 서버로 실행해 넘어오는 저장 경로만 본다. 실제 .env는 읽지 않는다."""
        paths = []

        def fake_build_service(*args, **kwargs):
            paths.append(kwargs["data_path"] if "data_path" in kwargs else args[1])
            return mock.MagicMock(), False

        before = os.getcwd()
        with tempfile.TemporaryDirectory() as folder:
            os.chdir(folder)
            try:
                with mock.patch.object(server, "build_service", fake_build_service), \
                        mock.patch.object(server, "make_server"), \
                        mock.patch.object(sys, "argv", ["server.py"]):
                    server.main()
            finally:
                os.chdir(before)
        self.assertEqual(len(paths), 1)
        self.assertEqual(os.path.normpath(paths[0]).split(os.sep)[-2:], ["data", "pet.json"])


if __name__ == "__main__":
    unittest.main()

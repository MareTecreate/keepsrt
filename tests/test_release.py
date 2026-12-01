import errno
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import keepsrt
from tools.build_release import build_release


class ReleaseTests(unittest.TestCase):
    def test_portable_zip_checksum_and_command_in_an_empty_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = build_release(root)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(archive.with_suffix(".zip.sha256").read_text(encoding="ascii"),
                             f"{digest}  {archive.name}\n")
            self.assertEqual(hashlib.sha256(build_release(root).read_bytes()).hexdigest(), digest)
            with ZipFile(archive) as package:
                self.assertIsNone(package.testzip())
                self.assertEqual({name.split("/", 1)[1] for name in package.namelist()}, {
                    "keepsrt.py", "README.txt", "LICENSE",
                    "examples/recording.srt", "examples/keep.csv", "examples/expected.srt",
                })
                package.extractall(root)
            folder = root / archive.stem
            # Skip site packages and exercise output on a restrictive text pipe.
            env = dict(os.environ, PYTHONIOENCODING="ascii:strict")
            env.pop("PYTHONPATH", None)
            entry = [sys.executable, "-S", str(folder / "keepsrt.py")]
            args = ["examples/recording.srt", "examples/keep.csv", "-o", "編集字幕.srt"]
            subprocess.run([*entry, *args], cwd=folder, env=env, check=True, capture_output=True, timeout=30)
            actual = (folder / "編集字幕.srt").read_text(encoding="utf-8")
            expected = (folder / "examples/expected.srt").read_text(encoding="utf-8")
            self.assertEqual(actual, expected)

    def test_volume_without_hardlinks(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp) / "stage", Path(temp) / "new"
            source.write_bytes(b"complete")
            with patch("os.link", side_effect=OSError(errno.ENOTSUP, "unsupported")):
                keepsrt.publish_posix(str(source), dest)
                self.assertEqual(dest.read_bytes(), b"complete")
                dest.write_bytes(b"keep")
                with self.assertRaises(FileExistsError):
                    keepsrt.publish_posix(str(source), dest)
                self.assertEqual(dest.read_bytes(), b"keep")

    def test_failed_exclusive_copy_removes_partial_result(self):
        with tempfile.TemporaryDirectory() as temp:
            source, dest = Path(temp) / "stage", Path(temp) / "new"
            source.write_bytes(b"complete")
            with patch("os.link", side_effect=OSError(errno.EPERM, "unsupported")):
                with patch("shutil.copyfileobj", side_effect=OSError(errno.ENOSPC, "full")):
                    with self.assertRaises(OSError):
                        keepsrt.publish_posix(str(source), dest)
            self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()

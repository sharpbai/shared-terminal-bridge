import concurrent.futures
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from stb_cli.command_input import consume_file


class CommandFileTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.patcher = patch("stb_cli.command_input.COMMAND_DIR", self.root)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def put(self, raw):
        ref = hashlib.sha256(raw).hexdigest()[:16]
        path = self.root / (ref + ".cmd")
        path.write_bytes(raw)
        return ref, path

    def test_bytes_preserved_and_consumed_once(self):
        raw = r"""awk '{print $1}' 中文; echo '\n'""".encode()
        ref, path = self.put(raw)
        self.assertEqual(consume_file(ref).encode(), raw)
        self.assertFalse(path.exists())
        with self.assertRaisesRegex(RuntimeError, "FILE_NOT_FOUND"):
            consume_file(ref)

    def test_invalid_content_retained(self):
        for raw in (b"", b"\xff", b"echo\n", b"x"*65537):
            ref, path = self.put(raw)
            with self.assertRaises(RuntimeError):
                consume_file(ref)
            self.assertTrue(path.exists())
            path.unlink()
        ref, path = self.put(b"pwd")
        path.write_bytes(b"ls")
        with self.assertRaisesRegex(RuntimeError, "DIGEST_MISMATCH"):
            consume_file(ref)
        self.assertTrue(path.exists())

    def test_delete_failure_retains_file(self):
        ref, path = self.put(b"pwd")
        with patch.object(Path, "unlink", side_effect=PermissionError):
            with self.assertRaisesRegex(RuntimeError, "DELETE_FAILED"):
                consume_file(ref)
        self.assertTrue(path.exists())

    def test_symlink_and_invalid_ref(self):
        ref, path = self.put(b"pwd")
        path.unlink()
        target = self.root / "target"
        target.write_bytes(b"pwd")
        path.symlink_to(target)
        with self.assertRaises(RuntimeError):
            consume_file(ref)
        for ref in ("../target", "a"*15, "A"*16):
            with self.assertRaises(RuntimeError):
                consume_file(ref)

    def test_parallel_consumers_only_one_wins(self):
        ref, _ = self.put(b"pwd")
        def consume():
            try:
                return consume_file(ref)
            except RuntimeError:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(lambda _: consume(), range(2))).count("pwd"), 1)

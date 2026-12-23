"""Offline regression suite; discovery remains python -m unittest discover -s tests."""

from contextlib import ExitStack
import hashlib
import unittest


if not hasattr(unittest.TestCase, "enterContext"):
    # R30 and R31 pin their test modules. Keep context cleanup on the test case.
    def _enter_context(self, manager):
        stack = ExitStack()
        value = stack.enter_context(manager)
        self.addCleanup(stack.close)
        return value

    unittest.TestCase.enterContext = _enter_context


if not hasattr(hashlib, "file_digest"):
    # Frozen R29 and R34 readers use Python 3.11's file_digest(file, "sha256").
    # Supply that API only in the Python 3.10 test process. Hash every input byte.
    def _file_digest(file, digest):
        result = hashlib.new(digest) if isinstance(digest, str) else digest()
        for block in iter(lambda: file.read(256 * 1024), b""):
            result.update(block)
        return result

    hashlib.file_digest = _file_digest

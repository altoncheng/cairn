"""The privacy scan can't read inside a binary file, so it blocks all but the ones checked by eye."""
import hashlib
import os
import shutil
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "scripts"))
import privacy_scan  # noqa: E402

IMAGE = b"\x89PNG\r\n\x1a\n\xff\xfe made-up picture"


class ReviewedBinaries(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="okf-privacy-")
        self.addCleanup(shutil.rmtree, self.root)
        old = privacy_scan.ROOT
        privacy_scan.ROOT = self.root
        self.addCleanup(setattr, privacy_scan, "ROOT", old)
        self.write("docs/a.png", IMAGE)

    def write(self, rel, data):
        path = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def allow(self, rel, data):
        self.write(".privacy-reviewed",
                   ("# checked by eye\n%s  %s\n" % (hashlib.sha256(data).hexdigest(), rel)).encode())

    def blocked(self, rel):
        return any("binary file" in kind for _, _, kind in privacy_scan.scan([rel]))

    def test_an_unlisted_binary_is_blocked(self):
        self.assertTrue(self.blocked("docs/a.png"))

    def test_the_exact_listed_file_passes(self):
        self.allow("docs/a.png", IMAGE)
        self.assertFalse(self.blocked("docs/a.png"))

    def test_a_changed_file_is_blocked_again(self):
        self.allow("docs/a.png", IMAGE)
        self.write("docs/a.png", IMAGE + b"\xff")
        self.assertTrue(self.blocked("docs/a.png"))

    def test_the_same_bytes_elsewhere_are_blocked(self):
        self.allow("docs/a.png", IMAGE)
        self.write("docs/b.png", IMAGE)
        self.assertTrue(self.blocked("docs/b.png"))

    def test_a_listed_text_file_is_still_scanned(self):
        text = ("see /" + "Users/someone/notes\n").encode()
        self.write("docs/a.md", text)
        self.allow("docs/a.md", text)
        self.assertEqual([k for _, _, k in privacy_scan.scan(["docs/a.md"])], ["home directory path"])


if __name__ == "__main__":
    unittest.main()

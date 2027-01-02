import unittest

from sources import camperscaravans as C


class LinkOnly(unittest.TestCase):
    def test_never_read(self):
        self.assertTrue(C.BLOCKED)
        self.assertFalse(hasattr(C, "search") or hasattr(C, "details"))
        self.assertTrue(C.LINK.startswith(C.BASE))


if __name__ == "__main__":
    unittest.main()

"""Test del parsing dei metadati HID sysfs."""

import tempfile
import unittest
from pathlib import Path

from ajz_sfl.discover import _hid_id, _read_uevent


class UeventTest(unittest.TestCase):
    def test_reads_newline_and_nul_separated_uevents(self):
        fields = (
            b"HID_ID=0003:0000A8A5:00002255",
            b"HID_NAME=YJX-CHIP AJAZZ 2.4G",
        )
        for separator in (b"\n", b"\0"):
            with self.subTest(separator=separator):
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "uevent"
                    path.write_bytes(separator.join(fields) + separator)
                    info = _read_uevent(path)

                self.assertEqual(info["HID_NAME"], "YJX-CHIP AJAZZ 2.4G")
                self.assertEqual(_hid_id(info), (0xA8A5, 0x2255))


if __name__ == "__main__":
    unittest.main()

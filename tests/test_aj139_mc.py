"""Tests for the AJ139 V2 MC HID packet codec."""

import unittest

from ajz_sfl.aj139_mc import parse_config, read_request, write_config
from ajz_sfl.transport import HidError


class Aj139CodecTest(unittest.TestCase):
    def setUp(self):
        self.report = bytearray(64)
        self.report[0:3] = b"\xaa\x0e\xa5"
        self.report[4] = 0x30
        self.report[10] = 0x02
        self.report[11] = 6
        self.report[12] = 4
        self.report[25:43] = bytes(range(18))
        self.report[48] = 1
        self.stages = [400, 800, 1200, 1600, 2400, 3200]
        for index, dpi in enumerate(self.stages):
            self.report[13 + index * 2 : 15 + index * 2] = dpi.to_bytes(2, "little")

    def test_read_request_checksum(self):
        packet = read_request(0x0E, 0x30)
        self.assertEqual(len(packet), 64)
        self.assertEqual(packet[:5], b"\x55\x0e\xa5\x30\x30")
        self.assertEqual(packet[3], sum(packet[4:]) & 0xFF)

    def test_config_decode_and_write_preserves_other_settings(self):
        decoded = parse_config(bytes(self.report))
        self.assertEqual(decoded, {"count": 6, "active": 4, "stages": self.stages})

        packet = write_config(bytes(self.report), self.stages, 2, 4)
        self.assertEqual(packet[:5], bytes((0x55, 0x0F, 0xAE, packet[3], 0x30)))
        self.assertEqual(packet[10], self.report[10])
        self.assertEqual(packet[25:43], self.report[25:43])
        self.assertEqual(packet[48], self.report[48])
        self.assertEqual(packet[11:13], bytes((4, 2)))
        self.assertEqual(packet[3], sum(packet[4:]) & 0xFF)

    def test_rejects_malformed_config_and_dpi(self):
        with self.assertRaises(HidError):
            parse_config(bytes(64))
        with self.assertRaises(ValueError):
            write_config(bytes(self.report), [50] * 6, 6, 5)
        with self.assertRaises(ValueError):
            write_config(bytes(self.report), [49] + [50] * 5, 1, 6)


if __name__ == "__main__":
    unittest.main()

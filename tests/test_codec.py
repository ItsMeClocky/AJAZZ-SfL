"""Controlli sul codec, senza hardware."""

import unittest

from ajz_sfl.codec_mouse import (
    FACTORY_BUTTONS,
    button_write,
    checksum_ok,
    colour_write,
    decode_dpi,
    dpi_write,
    encode_dpi,
    frame,
    lighting_write,
    macro_frames,
    parse_dpi,
    parse_info,
    rate_write,
    rates_for_capability,
    reset_frame,
)


class CodecTest(unittest.TestCase):
    def test_documented_info_checksum(self):
        report = bytearray(32)
        report[0] = 0x10
        report[2] = 0x01
        report[3] = 0x0B
        report[4:8] = b"M179"
        report[10] = 0x95
        report[11] = 0x01
        report[13] = 0x52
        report[31] = sum(report[4:31]) & 0xFF
        self.assertEqual(report[31], 0xD6)
        self.assertTrue(checksum_ok(report))
        info = parse_info(bytes(report))
        self.assertEqual(info["id"], "M179")
        self.assertEqual(info["sensor"], 0x95)
        self.assertEqual(info["battery"], 0x52)
        self.assertFalse(info["online"])

    def test_dpi_roundtrip_paw3395(self):
        stages = [400, 800, 1200, 1600, 2400, 3200]
        packet = dpi_write(0x95, stages, 4, 6)
        self.assertEqual(packet[0], 0x03)
        self.assertEqual(packet[3], 25)
        self.assertTrue(checksum_ok(packet))
        self.assertEqual(encode_dpi(0x95, 2400), 47)
        self.assertEqual(decode_dpi(0x95, 47), 2400)
        # La lettura ha la stessa disposizione a 4 byte per stadio.
        reply = bytearray(32)
        reply[0] = 0x13
        reply[3] = 25
        reply[4] = (4 << 4) | 6
        for index, dpi in enumerate(stages):
            raw = encode_dpi(0x95, dpi)
            reply[5 + index * 4] = raw & 0xFF
            reply[6 + index * 4] = (raw >> 8) & 0xFF
        active, count, parsed = parse_dpi(0x95, bytes(reply))
        self.assertEqual((active, count, parsed), (4, 6, stages))

    def test_rate_and_resets(self):
        packet = rate_write(1000)
        self.assertEqual(packet[4], 0x01)
        self.assertEqual(rates_for_capability(0x01), (125, 250, 500, 1000))
        self.assertEqual(rates_for_capability(0x40)[-1], 8000)
        self.assertEqual(reset_frame("factory")[0], 0x0F)
        self.assertEqual(reset_frame("factory")[4], 0xFF)

    def test_lighting_constant_and_buttons(self):
        packet = lighting_write(3, 2, 0, (255, 0, 255))
        self.assertEqual(list(packet[4:9]), [3, 0x20, 255, 0, 255])
        colours = [(index, 0, 0) for index in range(6)]
        painted = colour_write(colours)
        self.assertEqual(painted[3], 18)
        mapped = button_write(FACTORY_BUTTONS)
        self.assertEqual(mapped[3], 0x0F)
        self.assertEqual(mapped[4:22], FACTORY_BUTTONS)

    def test_macro_is_chunked_after_six_events(self):
        short = macro_frames(3, [(0x30, 0x04, 40), (0xB0, 0x04, 40)])
        self.assertEqual(len(short), 1)
        self.assertEqual(short[0][4], 3)
        long = macro_frames(1, [(0x30, 0x04, 10)] * 8)
        self.assertGreater(len(long), 1)
        self.assertTrue(all(checksum_ok(packet) for packet in long))

    def test_frame_rejects_firmware_sized_payload(self):
        with self.assertRaises(ValueError):
            frame(0x01, 0x01, b"\x00" * 28)


if __name__ == "__main__":
    unittest.main()

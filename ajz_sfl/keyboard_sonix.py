"""Luci delle tastiere AJAZZ con pagina HID 0xFF13 (famiglia di comandi 04).

La sequenza è quella descritta per AK820 Pro e AK870: apertura, blocco luci,
chiusura, salvataggio. Se l'apertura non riceve l'ack, non parte nessun altro
pacchetto. Mappa tasti, macro e schermo non vengono inviati: su un firmware
diverso della stessa famiglia un comando dello schermo cancella l'immagine
già salvata nella tastiera.
"""

from __future__ import annotations

import time

from ajz_sfl.transport import HidError, Hidraw

LIGHT_MODES = (
    (0, "0 — Spento"),
    (1, "1"),
    (2, "2"),
    (3, "3"),
    (4, "4"),
    (5, "5"),
    (6, "6"),
    (7, "7"),
    (8, "8"),
    (9, "9"),
    (10, "10"),
    (11, "11"),
    (12, "12"),
    (13, "13"),
    (14, "14"),
    (15, "15"),
    (16, "16"),
    (17, "17"),
    (18, "18"),
    (19, "19"),
)


def _header(opcode: int, following: int = 0) -> bytes:
    packet = bytearray(64)
    packet[0] = 0x04
    packet[1] = opcode & 0xFF
    packet[8] = following & 0xFF
    return bytes(packet)


def _acked(reply: bytes) -> bool:
    # Risposta tipica all'apertura: 04 18 00 01, con il flag in byte 4.
    if len(reply) < 5:
        return False
    body = reply[1:] if reply[0] == 0x00 else reply
    if len(body) >= 5 and body[0] == 0x04 and body[4] == 0x01:
        return True
    if len(body) >= 5 and body[4] == 0x01:
        return True
    return False


def set_lighting(
    path: str,
    mode: int,
    red: int,
    green: int,
    blue: int,
    rainbow: bool,
    brightness: int,
    speed: int,
    direction: int,
) -> None:
    if not 0 <= mode <= 19:
        raise HidError("la modalità luce di questa famiglia va da 0 a 19")
    brightness = max(0, min(5, brightness))
    speed = max(0, min(5, speed))
    direction = max(0, min(255, direction))
    block = bytearray(64)
    block[0] = mode
    block[1] = red & 0xFF
    block[2] = green & 0xFF
    block[3] = blue & 0xFF
    block[8] = 1 if rainbow else 0
    block[9] = brightness
    block[10] = speed
    block[11] = direction & 0xFF
    block[14] = 0xAA
    block[15] = 0x55

    with Hidraw(path) as hid:
        opening = hid.feature(_header(0x18, 0))
        if not _acked(opening):
            raise HidError(
                "La tastiera non ha accettato l'apertura della sessione. "
                "AJZ SfL si è fermato e non ha inviato il resto."
            )
        time.sleep(0.035)
        hid.feature(_header(0x13, 1))
        time.sleep(0.035)
        hid.feature(bytes(block))
        time.sleep(0.035)
        hid.feature(_header(0x02, 0))
        time.sleep(0.035)
        hid.feature(_header(0xF0, 0))

"""Protocollo HID dell'AJAZZ AJ139 V2 MC su USB e ricevitore 2.4 GHz."""

from __future__ import annotations

import time

from ajz_sfl.transport import HidError, Hidraw

REPORT_SIZE = 64
DPI_MIN = 50
DPI_MAX = 26000


def _checksum(packet: bytearray) -> int:
    return sum(packet[4:REPORT_SIZE]) & 0xFF


def read_request(command: int, length: int) -> bytes:
    packet = bytearray(REPORT_SIZE)
    packet[0:3] = bytes((0x55, command, 0xA5))
    packet[4] = length
    packet[3] = _checksum(packet)
    return bytes(packet)


def parse_config(report: bytes) -> dict[str, int | list[int]]:
    if len(report) < REPORT_SIZE or report[0:3] != b"\xaa\x0e\xa5":
        raise HidError("risposta di configurazione AJ139 V2 MC non valida")
    count = report[11]
    active = report[12]
    if not 1 <= count <= 6 or not 1 <= active <= 6:
        raise HidError("numero di stadi DPI non valido")
    stages = [
        int.from_bytes(report[13 + index * 2 : 15 + index * 2], "little")
        for index in range(6)
    ]
    if any(not DPI_MIN <= dpi <= DPI_MAX for dpi in stages):
        raise HidError("valore DPI fuori range nella configurazione del mouse")
    return {"count": count, "active": active, "stages": stages}


def write_config(
    report: bytes,
    stages: list[int],
    active: int,
    count: int,
) -> bytes:
    if len(report) < REPORT_SIZE or report[0:3] != b"\xaa\x0e\xa5":
        raise HidError("serve prima una configurazione valida del mouse")
    if len(stages) != 6:
        raise ValueError("servono 6 stadi DPI")
    if not 1 <= count <= 6 or not 1 <= active <= count:
        raise ValueError("stadio attivo o numero di stadi fuori range")
    if any(not DPI_MIN <= int(dpi) <= DPI_MAX for dpi in stages):
        raise ValueError("i DPI devono essere compresi tra 50 e 26000")

    packet = bytearray(report[:REPORT_SIZE])
    packet[0:3] = b"\x55\x0f\xae"
    packet[4] = 0x30
    packet[11] = count
    packet[12] = active
    for index, dpi in enumerate(stages):
        packet[13 + index * 2 : 15 + index * 2] = int(dpi).to_bytes(2, "little")
    packet[3] = _checksum(packet)
    return bytes(packet)


class Aj139Session:
    def __init__(self, path: str):
        self.path = path
        self._hid: Hidraw | None = None

    def open(self) -> None:
        self._hid = Hidraw(self.path)

    def close(self) -> None:
        if self._hid is not None:
            self._hid.close()
            self._hid = None

    def __enter__(self) -> "Aj139Session":
        self.open()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def transact(self, packet: bytes, timeout: float = 1.5) -> bytes:
        if self._hid is None:
            raise HidError("sessione chiusa")
        if len(packet) != REPORT_SIZE:
            raise ValueError("il report AJ139 deve essere di 64 byte")

        self._hid.write(packet)
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            data = self._hid.read(remaining)
            if data is None:
                break
            if len(data) == REPORT_SIZE + 1 and data[0] == 0:
                data = data[1:]
            if len(data) < REPORT_SIZE:
                continue
            response = data[:REPORT_SIZE]
            if response[0] != 0xAA or response[1] != packet[1] or response[2] != packet[2]:
                continue
            return response
        raise HidError("nessuna risposta dal mouse AJ139 V2 MC")

    def refresh(self) -> dict[str, int | list[int]]:
        report = self.transact(read_request(0x0E, 0x30))
        return parse_config(report)

    def apply_dpi(self, stages: list[int], active: int, count: int) -> dict[str, int | list[int]]:
        current = self.transact(read_request(0x0E, 0x30))
        request = write_config(current, stages, active, count)
        self.transact(request)
        updated = self.refresh()
        if updated["count"] != count or updated["active"] != active or updated["stages"] != stages:
            raise HidError("il mouse non ha confermato i nuovi valori DPI")
        return updated

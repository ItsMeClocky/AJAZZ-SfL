"""Accesso a /dev/hidraw. Nessun comando viene inviato da questo modulo da solo."""

from __future__ import annotations

import os
import select
import time

# _IOC(dir, type, nr, size) con dir = read|write, type = 'H'.
_IOC_READ = 2
_IOC_WRITE = 1
_IOC_NRSHIFT = 0
_IOC_TYPESHIFT = 8
_IOC_SIZESHIFT = 16
_IOC_DIRSHIFT = 30


def _ioc(direction: int, number: int, size: int) -> int:
    return (
        (direction << _IOC_DIRSHIFT)
        | (ord("H") << _IOC_TYPESHIFT)
        | (number << _IOC_NRSHIFT)
        | (size << _IOC_SIZESHIFT)
    )


def hid_feature_ioctl(size: int, *, write: bool) -> int:
    direction = _IOC_READ | _IOC_WRITE
    number = 0x06 if write else 0x07
    return _ioc(direction, number, size)


class HidError(Exception):
    pass


class DeviceAsleep(HidError):
    pass


class DeviceBusy(HidError):
    pass


class Hidraw:
    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def __enter__(self) -> "Hidraw":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def write(self, payload: bytes, report_id: int = 0) -> None:
        os.write(self.fd, bytes((report_id,)) + payload)

    def read(self, timeout: float) -> bytes | None:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            ready, _, _ = select.select([self.fd], [], [], remaining)
            if not ready:
                return None
            try:
                data = os.read(self.fd, 4096)
            except BlockingIOError:
                continue
            if data:
                return data

    def feature(self, payload: bytes, report_id: int = 0) -> bytes:
        import fcntl

        buffer = bytearray(bytes((report_id,)) + payload)
        fcntl.ioctl(self.fd, hid_feature_ioctl(len(buffer), write=True), buffer)
        time.sleep(0.035)
        got = bytearray(len(buffer))
        try:
            fcntl.ioctl(self.fd, hid_feature_ioctl(len(got), write=False), got)
        except OSError:
            return bytes(buffer)
        return bytes(got)

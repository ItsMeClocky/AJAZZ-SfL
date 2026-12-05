"""Elenco delle periferiche AJAZZ visibili al kernel, senza aprirle in scrittura."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Mouse della tabella USB di AJAZZ Driver (X): stesso canale MI_02 a 32 byte.
DRIVERX_IDS = {
    (0x248A, 0x5B2E),
    (0x248A, 0x5C2E),
    (0x248A, 0x5D2E),
    (0x248A, 0x5E2E),
    (0x248A, 0x5B2F),
    (0x248A, 0x5C2F),
    (0x249A, 0x5B2F),
    (0x249A, 0x5C2F),
}

AJ139_MC_IDS = {
    (0xA8A4, 0x2255),
    (0xA8A5, 0x2255),
}

# Nomi che il dispositivo stesso riporta. Non basta "AK": troppi omonimi.
NAME_MARKERS = (
    "AJAZZ",
    "AJAZZMOUSE",
    "黑爵",
    "AK820",
    "AK870",
    "AK873",
    "AK680",
    "AK980",
    "AK992",
    "AK966",
    "AK35",
    "AK33",
    "AKS068",
    "AKS075",
    "AJ139",
    "AJ159",
    "AJ179",
    "AJ199",
    "T500",
)

DRIVERX_MODELS = (
    "AJ139 PRO",
    "AJ139 V2 PRO",
    "AJ159",
    "AJ159 MC",
    "AJ159P MC",
    "AJ179",
    "AJ179P MC",
    "AJ179 V2",
    "AJ179 V2 MAX",
    "T500",
)


@dataclass
class Interface:
    hidraw: str
    path: str
    name: str
    phys: str
    uniq: str
    interface: str
    usage_pages: tuple[int, ...] = ()
    writable: bool = False


@dataclass
class FoundDevice:
    key: str
    name: str
    vid: int
    pid: int
    kind: str
    interfaces: list[Interface] = field(default_factory=list)
    config: Interface | None = None

    @property
    def id_text(self) -> str:
        return f"{self.vid:04x}:{self.pid:04x}"

    @property
    def writable(self) -> bool:
        if self.config is None:
            return False
        return self.config.writable


def _usage_pages(descriptor: bytes) -> tuple[int, ...]:
    pages: list[int] = []
    index = 0
    while index < len(descriptor):
        prefix = descriptor[index]
        index += 1
        size_code = prefix & 0x03
        size = (4 if size_code == 3 else size_code)
        if index + size > len(descriptor):
            break
        value = int.from_bytes(descriptor[index : index + size], "little")
        index += size
        # Global item, tag Usage Page (0x04). Il byte di tipo è 0x04 | size.
        if (prefix & 0xFC) == 0x04:
            pages.append(value)
    return tuple(dict.fromkeys(pages))


def _hid_id(uevent: dict[str, str]) -> tuple[int, int] | None:
    # HID_ID=0003:0000A8A5:00002255
    parts = uevent.get("HID_ID", "").split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[1], 16), int(parts[2], 16)
    except ValueError:
        return None


def _read_uevent(path: Path) -> dict[str, str]:
    raw = path.read_bytes().replace(b"\0", b"\n").splitlines()
    info: dict[str, str] = {}
    for line in raw:
        if b"=" in line:
            key, value = line.split(b"=", 1)
            info[key.decode()] = value.decode(errors="replace")
    return info


def _looks_like_ajazz(name: str) -> bool:
    folded = name.upper()
    return any(marker.upper() in folded or marker in name for marker in NAME_MARKERS)


def _kind(vid: int, pid: int, name: str, pages: set[int]) -> str | None:
    if (vid, pid) in DRIVERX_IDS:
        return "mouse-driverx"
    if (vid, pid) in AJ139_MC_IDS and 0xFF01 in pages:
        return "mouse-aj139-mc"
    if 0xFF13 in pages and _looks_like_ajazz(name):
        return "keyboard-sonix"
    if _looks_like_ajazz(name):
        return "ajazz"
    return None


def _usb_parent(device_sysfs: Path) -> Path:
    # .../1-3/1-3:1.2/0003:VID:PID.0003  →  .../1-3
    return device_sysfs.resolve().parent.parent


def scan(sysfs: str = "/sys/class/hidraw") -> list[FoundDevice]:
    root = Path(sysfs)
    if not root.is_dir():
        return []
    grouped: dict[str, FoundDevice] = {}
    for node in sorted(root.iterdir()):
        device = node / "device"
        uevent_path = device / "uevent"
        if not uevent_path.exists():
            continue
        info = _read_uevent(uevent_path)
        parsed = _hid_id(info)
        if parsed is None:
            continue
        vid, pid = parsed
        name = info.get("HID_NAME", node.name)
        descriptor = b""
        desc_path = device / "report_descriptor"
        if desc_path.exists():
            descriptor = desc_path.read_bytes()
        pages = set(_usage_pages(descriptor))
        kind = _kind(vid, pid, name, pages)
        if kind is None:
            continue
        parent = _usb_parent(device)
        key = str(parent)
        dev_path = f"/dev/{node.name}"
        iface = Interface(
            hidraw=node.name,
            path=dev_path,
            name=name,
            phys=info.get("HID_PHYS", ""),
            uniq=info.get("HID_UNIQ", ""),
            interface=device.resolve().parent.name,
            usage_pages=tuple(sorted(pages)),
            writable=os.access(dev_path, os.W_OK),
        )
        found = grouped.get(key)
        if found is None:
            found = FoundDevice(key=key, name=name.strip(), vid=vid, pid=pid, kind=kind)
            grouped[key] = found
        found.interfaces.append(iface)
        # Se un'interfaccia è il canale noto e un'altra ha solo il nome, vince il protocollo.
        if found.kind == "ajazz" and kind != "ajazz":
            found.kind = kind
        if kind == "mouse-driverx" and iface.interface.endswith(":1.2"):
            found.config = iface
        elif kind == "mouse-aj139-mc" and 0xFF01 in pages:
            found.config = iface
        elif kind == "keyboard-sonix" and 0xFF13 in pages:
            found.config = iface
        if found.config is None and iface.writable:
            found.config = iface
    devices = list(grouped.values())
    for device in devices:
        if device.kind == "mouse-driverx" and device.config is None:
            for iface in device.interfaces:
                if iface.interface.endswith(":1.2"):
                    device.config = iface
                    break
        if device.config is None and device.interfaces:
            device.config = device.interfaces[0]
        # Il nome più utile è quello che contiene AJAZZ, se c'è.
        for iface in device.interfaces:
            if "AJAZZ" in iface.name.upper() or "黑爵" in iface.name:
                device.name = iface.name.strip()
                break
    devices.sort(key=lambda item: (item.kind, item.name, item.id_text))
    return devices

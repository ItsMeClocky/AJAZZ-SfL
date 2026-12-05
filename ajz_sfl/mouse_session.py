"""Sessione verso un mouse AJAZZ Driver (X). Ogni scrittura è un comando del driver."""

from __future__ import annotations

from ajz_sfl import codec_mouse as codec
from ajz_sfl.transport import DeviceAsleep, HidError, Hidraw


class MouseSession:
    def __init__(self, path: str):
        self.path = path
        self._hid: Hidraw | None = None
        self.info: dict | None = None

    def open(self) -> None:
        self._hid = Hidraw(self.path)

    def close(self) -> None:
        if self._hid is not None:
            self._hid.close()
            self._hid = None

    def __enter__(self) -> "MouseSession":
        self.open()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def transact(self, packet: bytes, timeout: float = 3.5) -> bytes:
        if self._hid is None:
            raise HidError("sessione chiusa")
        self._hid.write(packet, report_id=0)
        deadline_reads = 0
        while deadline_reads < 40:
            deadline_reads += 1
            data = self._hid.read(timeout if deadline_reads == 1 else 0.15)
            if data is None:
                break
            if len(data) == 33 and data[0] == 0x00:
                data = data[1:]
            if len(data) < 32:
                continue
            report = data[:32]
            if report[0] == 0xC0:
                continue
            if report[0] != packet[0]:
                continue
            if report[1] == 0x02:
                raise DeviceAsleep("Il mouse è in standby o fuori portata. Muovilo e riprova.")
            if report[1] == 0x01:
                raise DeviceAsleep("Il ricevitore non ha avuto risposta dal mouse. Muovilo e riprova.")
            if report[1] != 0x00:
                raise HidError(f"il mouse ha rifiutato il comando (stato {report[1]:02x})")
            return report
        raise HidError("nessuna risposta dal mouse")

    def refresh(self) -> dict:
        info_report = self.transact(codec.read_frame(0x10))
        info = codec.parse_info(info_report)
        self.info = info
        state: dict = {"info": info}
        if not info["online"]:
            return state
        # Il driver invia 0x11 prima delle altre letture e ne ignora la risposta.
        try:
            self.transact(codec.read_frame(0x11), timeout=0.4)
        except (HidError, DeviceAsleep):
            pass
        state["rate"] = codec.parse_rate(self.transact(codec.read_frame(0x12)))
        state["dpi"] = codec.parse_dpi(info["sensor"], self.transact(codec.read_frame(0x13)))
        state["colours"] = codec.parse_colours(self.transact(codec.read_frame(0x14)))
        state["lighting"] = codec.parse_lighting(self.transact(codec.read_frame(0x15)))
        state["sensor"] = codec.parse_sensor(self.transact(codec.read_frame(0x16)))
        state["power"] = codec.parse_power(self.transact(codec.read_frame(0x17)))
        if info["firmware"] == (0, 0):
            try:
                fw = self.transact(codec.read_frame(0x20), timeout=0.8)
                state["receiver"] = f"{fw[4]:x}.{fw[5]:02x}"
            except (HidError, DeviceAsleep):
                state["receiver"] = None
        return state

    def apply_rate(self, hz: int) -> int | None:
        self.transact(codec.rate_write(hz))
        return codec.parse_rate(self.transact(codec.read_frame(0x12)))

    def apply_dpi(self, sensor: int, stages: list[int], active: int, count: int):
        self.transact(codec.dpi_write(sensor, stages, active, count))
        return codec.parse_dpi(sensor, self.transact(codec.read_frame(0x13)))

    def apply_colours(self, colours: list[tuple[int, int, int]]):
        self.transact(codec.colour_write(colours))
        return codec.parse_colours(self.transact(codec.read_frame(0x14)))

    def apply_lighting(self, mode: int, brightness: int, speed: int, colour, previous_mode: int | None):
        packet = codec.lighting_write(mode, brightness, speed, colour)
        self.transact(packet)
        # Cambiare modalità da solo ripristina i valori salvati di quella modalità.
        # Il driver invia lo stesso pacchetto una seconda volta per applicarli.
        if previous_mode is not None and previous_mode != mode:
            self.transact(packet)
        return codec.parse_lighting(self.transact(codec.read_frame(0x15)))

    def apply_sensor(self, lod: int, motion_sync: bool, angle_snap: bool):
        self.transact(codec.sensor_write(lod, motion_sync, angle_snap))
        return codec.parse_sensor(self.transact(codec.read_frame(0x16)))

    def apply_power(self, sleep_light: int, wake: bool, lights_off: bool, debounce: int):
        self.transact(codec.power_write(sleep_light, wake, lights_off, debounce))
        return codec.parse_power(self.transact(codec.read_frame(0x17)))

    def apply_buttons(self, mapping: bytes) -> None:
        self.transact(codec.button_write(mapping))

    def apply_macro(self, slot: int, events: list[tuple[int, int, int]]) -> None:
        for packet in codec.macro_frames(slot, events):
            self.transact(packet)

    def reset(self, kind: str) -> dict:
        self.transact(codec.reset_frame(kind))
        return self.refresh()

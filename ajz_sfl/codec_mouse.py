"""Codec del protocollo a 32 byte di AJAZZ Driver (X).

Il formato è quello pubblicato per il driver ufficiale 1.0.7.0: un report
da 32 byte, checksum sulla somma dei byte 4..30, comandi di lettura e
scrittura usati dall'applicazione Windows per DPI, frequenza, luci,
sensore, energia, tasti e macro. Non include il programmatore di firmware.
"""

from __future__ import annotations

RATES = (
    (125, 0x08),
    (250, 0x04),
    (500, 0x02),
    (1000, 0x01),
    (2000, 0x10),
    (4000, 0x20),
    (8000, 0x40),
)
RATE_BY_CODE = {code: hz for hz, code in RATES}
RATE_BY_HZ = {hz: code for hz, code in RATES}

# Valori che la pagina energia del driver elenca, in passi da 10 secondi.
SLEEP_OPTIONS = (
    (1, "10 secondi"),
    (3, "30 secondi"),
    (6, "1 minuto"),
    (12, "2 minuti"),
    (30, "5 minuti"),
    (60, "10 minuti"),
    (120, "20 minuti"),
    (180, "30 minuti"),
)

LIGHT_MODES = (
    (0, "Spento"),
    (1, "Flusso"),
    (2, "Respiro"),
    (3, "Colore fisso"),
    (4, "Neon"),
    (5, "Onda di colore"),
)

SENSOR_RANGE = {
    0x95: (50, 26000),
    0x96: (50, 32000),
    0x11: (50, 18000),
    0x05: (50, 12000),
    0x35: (100, 16000),
    0x25: (100, 10000),
    0x26: (200, 10000),
    0x04: (100, 8000),
    0x10: (100, 4800),
    0x12: (100, 4800),
}

BUTTON_NAMES = (
    "Sinistro",
    "Destro",
    "Centrale",
    "Laterale posteriore",
    "Laterale anteriore",
    "DPI",
)

FACTORY_BUTTONS = bytes(
    [
        0x10, 0x01, 0x00,
        0x10, 0x02, 0x00,
        0x10, 0x04, 0x00,
        0x10, 0x08, 0x00,
        0x10, 0x10, 0x00,
        0x40, 0x01, 0x00,
    ]
)


def sensor_range(sensor_id: int) -> tuple[int, int]:
    return SENSOR_RANGE.get(sensor_id, (50, 26000))


def rates_for_capability(flag: int) -> tuple[int, ...]:
    """Quante frequenze offre il driver in base al byte 11 di 0x10."""
    if flag & 0x40:
        return tuple(hz for hz, _ in RATES)
    if flag & 0x20:
        return tuple(hz for hz, _ in RATES[:6])
    # 0x10 sono le quattro frequenze classiche. Il mouse verificato
    # riporta 0x01 e accetta solo 125–1000 Hz: stesso elenco, per non
    # promettere 2/4/8 kHz a un dispositivo che non li ha.
    return tuple(hz for hz, _ in RATES[:4])


def frame(command: int, chunk: int, payload: bytes = b"") -> bytes:
    if not 0 <= command <= 0xFF:
        raise ValueError("comando fuori range")
    if len(payload) > 27:
        raise ValueError("payload oltre 27 byte: va spezzato")
    data = bytearray(32)
    data[0] = command
    data[1] = 0x00
    data[2] = chunk & 0xFF
    data[3] = len(payload)
    data[4 : 4 + len(payload)] = payload
    data[31] = sum(data[4:31]) & 0xFF
    return bytes(data)


def read_frame(command: int) -> bytes:
    return frame(command, 0x00, b"")


def checksum_ok(report: bytes) -> bool:
    if len(report) < 32:
        return False
    return (sum(report[4:31]) & 0xFF) == report[31]


def encode_dpi(sensor_id: int, dpi: int) -> int:
    lo, hi = sensor_range(sensor_id)
    dpi = max(lo, min(hi, int(dpi)))
    if sensor_id == 0x96:
        if dpi > 26000:
            return 519 + (dpi - 26000) // 1000
        return dpi // 50 - 1
    if sensor_id == 0x11:
        if dpi >= 13000:
            return 221 + (dpi - 13000) // 1000
        if dpi > 10000:
            return 200 + (dpi - 10000) // 100
        return dpi // 50
    if sensor_id == 0x05:
        if dpi > 6400:
            return 128 + (dpi - 6400) // 100
        return dpi // 50
    if sensor_id == 0x25:
        if dpi > 5000:
            return 50 + (dpi - 5000) // 500
        return dpi // 100
    if sensor_id == 0x26:
        if dpi > 5000:
            return 50 + (dpi - 5000) // 500
        return dpi // 100 - 1
    if sensor_id in (0x04, 0x10, 0x12, 0x35):
        return dpi // 100
    return dpi // 50 - 1


def decode_dpi(sensor_id: int, raw: int) -> int:
    raw = int(raw)
    if sensor_id == 0x96:
        if raw >= 521:
            return (raw - 494) * 1000
        return (raw + 1) * 50
    if sensor_id == 0x11:
        if raw >= 221:
            return 13000 + (raw - 221) * 1000
        if raw > 200:
            return 10000 + (raw - 200) * 100
        return raw * 50
    if sensor_id == 0x05:
        if raw > 128:
            return 6400 + (raw - 128) * 100
        return raw * 50
    if sensor_id == 0x25:
        if raw > 50:
            return 5000 + (raw - 50) * 500
        return raw * 100
    if sensor_id == 0x26:
        if raw > 50:
            return 5000 + (raw - 50) * 500
        return (raw + 1) * 100
    if sensor_id in (0x04, 0x10, 0x12, 0x35):
        return raw * 100
    return (raw + 1) * 50


def interpret_dpi(sensor_id: int, word: int) -> int:
    """Il mouse restituisce il valore codificato. Se quel numero è già un DPI plausibile, usalo."""
    decoded = decode_dpi(sensor_id, word)
    lo, hi = sensor_range(sensor_id)
    if lo <= decoded <= hi:
        return decoded
    if lo <= word <= hi:
        return word
    return decoded


def dpi_write(sensor_id: int, stages: list[int], active: int, count: int) -> bytes:
    if len(stages) != 6:
        raise ValueError("servono 6 stadi DPI")
    if not 0 <= active <= 5:
        raise ValueError("stadio attivo fuori range")
    count = max(1, min(6, count))
    payload = bytearray(25)
    payload[0] = ((active & 0x0F) << 4) | (count & 0x0F)
    for index, dpi in enumerate(stages):
        raw = encode_dpi(sensor_id, dpi) & 0xFFFF
        base = 1 + index * 4
        payload[base] = raw & 0xFF
        payload[base + 1] = (raw >> 8) & 0xFF
        payload[base + 2] = raw & 0xFF
        payload[base + 3] = (raw >> 8) & 0xFF
    return frame(0x03, 0x01, bytes(payload))


def parse_dpi(sensor_id: int, report: bytes) -> tuple[int, int, list[int]]:
    packed = report[4]
    active = (packed >> 4) & 0x0F
    count = packed & 0x0F
    stages = []
    for index in range(6):
        off = 5 + index * 4
        word = report[off] | (report[off + 1] << 8)
        stages.append(interpret_dpi(sensor_id, word))
    if not 1 <= count <= 6:
        count = 6
    if not 0 <= active <= 5:
        active = 0
    return active, count, stages


def colour_write(colours: list[tuple[int, int, int]]) -> bytes:
    if len(colours) != 6:
        raise ValueError("servono 6 colori")
    payload = bytearray()
    for red, green, blue in colours:
        payload += bytes((red & 0xFF, green & 0xFF, blue & 0xFF))
    return frame(0x04, 0x01, bytes(payload))


def parse_colours(report: bytes) -> list[tuple[int, int, int]]:
    colours = []
    for index in range(6):
        off = 4 + index * 3
        colours.append((report[off], report[off + 1], report[off + 2]))
    return colours


def _packed_light(brightness: int, speed: int) -> int:
    brightness = max(0, min(4, brightness))
    speed = max(0, min(4, speed))
    return ((brightness & 0x0F) << 4) | (speed & 0x0F)


def lighting_write(
    mode: int,
    brightness: int,
    speed: int,
    colour: tuple[int, int, int] = (255, 255, 255),
    palette: list[tuple[int, int, int]] | None = None,
) -> bytes:
    packed = _packed_light(brightness, speed)
    if mode in (0, 4, 5):
        payload = bytes((mode & 0xFF, packed))
    elif mode == 1:
        payload = bytes((mode, packed, 0x00))
    elif mode == 2:
        colours = list(palette or [])
        while len(colours) < 7:
            colours.append(colour)
        blob = bytearray((mode, packed, 0x07))
        for red, green, blue in colours[:7]:
            blob += bytes((red & 0xFF, green & 0xFF, blue & 0xFF))
        payload = bytes(blob)
    elif mode == 3:
        red, green, blue = colour
        payload = bytes((mode, packed, red & 0xFF, green & 0xFF, blue & 0xFF))
    else:
        raise ValueError("modalità luce sconosciuta")
    return frame(0x05, 0x01, payload)


def parse_lighting(report: bytes) -> tuple[int, int, int]:
    mode = report[4]
    packed = report[5]
    return mode, (packed >> 4) & 0x0F, packed & 0x0F


def sensor_write(lod: int, motion_sync: bool, angle_snap: bool) -> bytes:
    if lod not in (1, 2):
        raise ValueError("distanza di sollevamento: 1 oppure 2")
    payload = bytes((lod, 1 if motion_sync else 0, 1 if angle_snap else 0, 0, 0))
    return frame(0x06, 0x01, payload)


def parse_sensor(report: bytes) -> tuple[int, bool, bool]:
    lod = report[4] if report[4] in (1, 2) else 2
    return lod, report[5] != 0, report[6] != 0


def power_write(sleep_light: int, wake_on_move: bool, lights_off_on_move: bool, debounce_ms: int) -> bytes:
    debounce_ms = max(0, min(20, int(debounce_ms)))
    payload = bytes(
        (
            sleep_light & 0xFF,
            1 if wake_on_move else 0,
            1 if lights_off_on_move else 0,
            debounce_ms,
        )
    )
    return frame(0x07, 0x01, payload)


def parse_power(report: bytes) -> tuple[int, bool, bool, int]:
    return report[4], report[5] != 0, report[6] != 0, report[7]


def rate_write(hz: int) -> bytes:
    if hz not in RATE_BY_HZ:
        raise ValueError("frequenza non prevista dal driver")
    return frame(0x02, 0x01, bytes((RATE_BY_HZ[hz],)))


def parse_rate(report: bytes) -> int | None:
    return RATE_BY_CODE.get(report[4])


def button_write(mapping: bytes) -> bytes:
    if len(mapping) != 18:
        raise ValueError("la mappa tasti è di 18 byte")
    # Il driver scrive la lunghezza 0x0F anche se i byte del sesto tasto
    # stanno comunque nel payload. Va replicato così.
    data = bytearray(32)
    data[0] = 0x09
    data[2] = 0x01
    data[3] = 0x0F
    data[4 : 4 + 18] = mapping
    data[31] = sum(data[4:31]) & 0xFF
    return bytes(data)


def macro_frames(slot: int, events: list[tuple[int, int, int]]) -> list[bytes]:
    """events: (type, hid_or_mask, delay_ms). Il ritardo è la pausa dopo l'evento."""
    if not 0 <= slot <= 5:
        raise ValueError("slot macro = indice del tasto, 0–5")
    body = bytearray((slot & 0xFF,))
    for kind, code, delay in events:
        delay = max(1, min(65535, int(delay)))
        body += bytes((kind & 0xFF, delay & 0xFF, (delay >> 8) & 0xFF, code & 0xFF))
    if len(body) <= 27:
        return [frame(0x08, 0x01, bytes(body))]
    chunks = [body[i : i + 27] for i in range(0, len(body), 27)]
    count = len(chunks)
    return [frame(0x08, ((index & 0x0F) << 4) | (count & 0x0F), bytes(chunk)) for index, chunk in enumerate(chunks)]


def parse_info(report: bytes) -> dict:
    ident = bytes(report[4:8]).split(b"\x00", 1)[0]
    try:
        name = ident.decode("ascii")
    except UnicodeDecodeError:
        name = ident.hex()
    return {
        "ok": report[1] == 0x00,
        "status": report[1],
        "id": name,
        "firmware": (report[8], report[9]),
        "sensor": report[10],
        "rate_capability": report[11],
        "charging": report[12] == 0x01,
        "battery": report[13],
        "online": report[14] != 0,
    }


def reset_frame(kind: str) -> bytes:
    if kind == "rate":
        return frame(0x0D, 0x01, b"\x01")
    if kind == "lighting":
        return frame(0x0E, 0x01, b"\x01")
    if kind == "factory":
        return frame(0x0F, 0x01, b"\xff")
    raise ValueError("reset sconosciuto")

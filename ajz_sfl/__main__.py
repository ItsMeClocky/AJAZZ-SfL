"""Avvio di AJZ SfL: finestra, elenco dispositivi, oppure controllo interno."""

from __future__ import annotations

import argparse
import sys

from ajz_sfl import __version__
from ajz_sfl.discover import scan


def _list() -> int:
    devices = scan()
    if not devices:
        print("Nessuna periferica AJAZZ visibile.")
        return 0
    for device in devices:
        access = "scrivibile" if device.writable else "non scrivibile"
        print(f"{device.id_text}  {device.kind}  {access}")
        print(f"  {device.name}")
        for iface in device.interfaces:
            print(f"  {iface.path}  {iface.interface}  pagine={','.join(f'{p:04x}' for p in iface.usage_pages)}")
    return 0


def _self_test() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw

    from ajz_sfl.ui import AjzApplication

    app = AjzApplication()
    failed = []

    def stop(_app):
        window = _app.get_active_window()
        if window is None:
            failed.append("finestra assente")
        else:
            pages = [page.get_name() for page in window.stack.get_pages()]
            needed = {"empty", "info", "dpi", "aj139", "lights", "sensor", "buttons", "reset", "klights"}
            missing = needed.difference(pages)
            if missing:
                failed.append("pagine mancanti: " + ", ".join(sorted(missing)))
            else:
                visible = [page.get_name() for page in window.stack.get_pages() if page.get_visible()]
                try:
                    window._open_preferences()
                    if window._preferences_dialog is None:
                        failed.append("finestra impostazioni assente")
                    else:
                        print("tema automatico:", window.appearance.active_theme)
                except Exception as exc:
                    failed.append(f"impostazioni non disponibili: {exc}")
                print("finestre ok:", ", ".join(pages))
                print("visibili:", ", ".join(visible))
                print("dispositivi:", len(window._devices))
        _app.quit()

    app.connect_after("activate", stop)
    # activate è emesso da run; stop chiude subito dopo aver costruito la finestra.
    # Collegato due volte: do_activate crea la finestra, poi questo la controlla.
    status = app.run(["ajz-sfl"])
    if failed:
        print("; ".join(failed))
        return 1
    return 0 if status == 0 else status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ajz-sfl", description="AJAZZ SfL")
    parser.add_argument("--version", action="version", version=f"AJZ SfL {__version__}")
    parser.add_argument("--list", action="store_true", help="elenca le periferiche AJAZZ e esci")
    parser.add_argument("--self-test", action="store_true", help="apre la finestra e la chiude")
    args = parser.parse_args(argv)
    if args.list:
        return _list()
    if args.self_test:
        return _self_test()
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from ajz_sfl.ui import AjzApplication

    app = AjzApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())

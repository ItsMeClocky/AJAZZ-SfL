"""Finestra GTK4 / libadwaita di AJZ SfL."""

from __future__ import annotations

import threading
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk

from ajz_sfl.appearance import Appearance
from ajz_sfl.aj139_mc import Aj139Session
from ajz_sfl import codec_mouse as codec
from ajz_sfl import keyboard_sonix
from ajz_sfl.discover import DRIVERX_MODELS, FoundDevice, scan
from ajz_sfl.mouse_session import MouseSession
from ajz_sfl.themes import AUTO_THEME, DEFAULT_THEME
from ajz_sfl.transport import HidError

HID_KEYS = (
    ("A", 0x04), ("B", 0x05), ("C", 0x06), ("D", 0x07), ("E", 0x08),
    ("F", 0x09), ("G", 0x0A), ("H", 0x0B), ("I", 0x0C), ("J", 0x0D),
    ("K", 0x0E), ("L", 0x0F), ("M", 0x10), ("N", 0x11), ("O", 0x12),
    ("P", 0x13), ("Q", 0x14), ("R", 0x15), ("S", 0x16), ("T", 0x17),
    ("U", 0x18), ("V", 0x19), ("W", 0x1A), ("X", 0x1B), ("Y", 0x1C),
    ("Z", 0x1D), ("1", 0x1E), ("2", 0x1F), ("3", 0x20), ("4", 0x21),
    ("5", 0x22), ("6", 0x23), ("7", 0x24), ("8", 0x25), ("9", 0x26),
    ("0", 0x27), ("Invio", 0x28), ("Esc", 0x29), ("Backspace", 0x2A),
    ("Tab", 0x2B), ("Spazio", 0x2C), ("F1", 0x3A), ("F2", 0x3B),
    ("F3", 0x3C), ("F4", 0x3D), ("F5", 0x3E), ("F6", 0x3F), ("F7", 0x40),
    ("F8", 0x41), ("F9", 0x42), ("F10", 0x43), ("F11", 0x44), ("F12", 0x45),
)

MEDIA = (
    ("Play / pausa", 0xCD),
    ("Traccia successiva", 0xB5),
    ("Traccia precedente", 0xB6),
    ("Stop", 0xB7),
    ("Volume +", 0xE9),
    ("Volume −", 0xEA),
    ("Muto", 0xE2),
    ("Lettore", 0x0183),
    ("Calcolatrice", 0x0192),
    ("Computer", 0x0194),
    ("Browser", 0x0223),
    ("Posta", 0x018A),
)

MOUSE_MASKS = (
    ("Click sinistro", 0x01),
    ("Click destro", 0x02),
    ("Click centrale", 0x04),
    ("Indietro", 0x08),
    ("Avanti", 0x10),
)


def _rgba(red: int, green: int, blue: int) -> Gdk.RGBA:
    colour = Gdk.RGBA()
    colour.red = red / 255
    colour.green = green / 255
    colour.blue = blue / 255
    colour.alpha = 1
    return colour


def _from_rgba(colour: Gdk.RGBA) -> tuple[int, int, int]:
    return (
        int(round(colour.red * 255)),
        int(round(colour.green * 255)),
        int(round(colour.blue * 255)),
    )


def _combo(strings: list[str]) -> Adw.ComboRow:
    model = Gtk.StringList.new(strings)
    row = Adw.ComboRow()
    row.set_model(model)
    return row


@dataclass
class ButtonEditors:
    function: Adw.ComboRow
    mouse: Adw.ComboRow
    key: Adw.ComboRow
    media: Adw.ComboRow
    ctrl: Gtk.CheckButton
    shift: Gtk.CheckButton
    alt: Gtk.CheckButton
    super_key: Gtk.CheckButton
    fire_count: Adw.SpinRow
    fire_gap: Adw.SpinRow
    macro_mode: Adw.ComboRow
    macro_loops: Adw.SpinRow


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application):
        super().__init__(application=app, title="AJZ SfL")
        self.set_default_size(1040, 720)
        self.appearance = Appearance()
        self._preferences_dialog = None
        self._devices: list[FoundDevice] = []
        self._busy = False
        self._mouse_state: dict = {}

        self.toast = Adw.ToastOverlay()
        self.set_content(self.toast)

        split = Adw.NavigationSplitView()
        self.toast.set_child(split)

        sidebar = Adw.ToolbarView()
        side_header = Adw.HeaderBar()
        side_header.set_show_end_title_buttons(False)
        refresh = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh.set_tooltip_text("Cerca di nuovo i dispositivi")
        refresh.connect("clicked", lambda *_: self.reload())
        side_header.pack_start(refresh)
        sidebar.add_top_bar(side_header)
        self.device_list = Gtk.ListBox()
        self.device_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.device_list.add_css_class("navigation-sidebar")
        self.device_list.connect("row-selected", self._on_row)
        side_scroll = Gtk.ScrolledWindow()
        side_scroll.set_child(self.device_list)
        sidebar.set_content(side_scroll)
        split.set_sidebar(Adw.NavigationPage.new(sidebar, "Dispositivi"))

        content = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.switcher = Adw.ViewSwitcher()
        self.switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(self.switcher)
        preferences = Gtk.Button.new_from_icon_name("preferences-system-symbolic")
        preferences.set_tooltip_text("Impostazioni aspetto")
        preferences.connect("clicked", self._open_preferences)
        header.pack_end(preferences)
        about = Gtk.Button.new_from_icon_name("help-about-symbolic")
        about.connect("clicked", self._about)
        header.pack_end(about)
        content.add_top_bar(header)

        self.stack = Adw.ViewStack()
        self.switcher.set_stack(self.stack)
        self.banner = Adw.Banner()
        self.banner.set_revealed(False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self.banner)
        box.append(self.stack)
        self.stack.set_vexpand(True)
        content.set_content(box)
        split.set_content(Adw.NavigationPage.new(content, "AJZ SfL"))

        self._build_pages()
        self.reload()

    def _build_pages(self) -> None:
        self.empty = Adw.StatusPage()
        self.empty.set_icon_name("input-mouse-symbolic")
        self.empty.set_title("Nessuna periferica AJAZZ selezionata")
        self.empty.set_description(
            "Collega una tastiera o un mouse AJAZZ. L'elenco a sinistra mostra "
            "i dispositivi che il kernel vede, dal nome e dagli identificativi USB."
        )
        self.stack.add_titled_with_icon(self.empty, "empty", "Inizio", "go-home-symbolic")

        self.info_page = self._page_box()
        self.info_group = Adw.PreferencesGroup(title="Dispositivo")
        self.info_rows = Gtk.ListBox()
        self.info_rows.add_css_class("boxed-list")
        self.info_group.add(self.info_rows)
        self.info_page.append(self.info_group)
        self.stack.add_titled_with_icon(self._scroll(self.info_page), "info", "Dispositivo", "computer-symbolic")

        self._build_mouse_pages()
        self._build_keyboard_pages()
        self._show_only("empty")

    def _page_box(self) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_bottom(24)
        box.set_margin_start(12)
        box.set_margin_end(12)
        return box

    def _scroll(self, child: Gtk.Widget) -> Gtk.ScrolledWindow:
        scroll = Gtk.ScrolledWindow()
        scroll.set_child(child)
        return scroll

    def _build_mouse_pages(self) -> None:
        dpi = self._page_box()
        group = Adw.PreferencesGroup(title="Stadi DPI", description="Sei stadi, come nel software ufficiale. Lo stadio attivo è quello in uso.")
        self.dpi_count = _combo([str(n) for n in range(1, 7)])
        self.dpi_count.set_title("Stadi usati dal tasto DPI")
        self.dpi_count.set_selected(5)
        self.dpi_active = _combo([f"Stadio {n}" for n in range(1, 7)])
        self.dpi_active.set_title("Stadio attivo")
        group.add(self.dpi_count)
        group.add(self.dpi_active)
        self.dpi_spins: list[Adw.SpinRow] = []
        self.dpi_colours: list[Gtk.ColorDialogButton] = []
        dialog = Gtk.ColorDialog()
        for index in range(6):
            row = Adw.SpinRow.new_with_range(50, 26000, 50)
            row.set_title(f"Stadio {index + 1}")
            row.set_value(400 * (index + 1))
            colour = Gtk.ColorDialogButton(dialog=dialog)
            colour.set_rgba(_rgba(255, 0, 0))
            colour.set_valign(Gtk.Align.CENTER)
            row.add_suffix(colour)
            group.add(row)
            self.dpi_spins.append(row)
            self.dpi_colours.append(colour)
        apply = Gtk.Button(label="Scrivi DPI e colori")
        apply.add_css_class("suggested-action")
        apply.set_halign(Gtk.Align.END)
        apply.connect("clicked", lambda *_: self._apply_dpi())
        group.add(apply)
        dpi.append(group)
        self.stack.add_titled_with_icon(self._scroll(dpi), "dpi", "DPI", "find-location-symbolic")

        aj139 = self._page_box()
        aj139_group = Adw.PreferencesGroup(
            title="AJ139 V2 MC",
            description="Modifica solo gli stadi DPI. Le altre impostazioni già salvate nel mouse vengono preservate.",
        )
        self.aj139_count = _combo([str(n) for n in range(1, 7)])
        self.aj139_count.set_title("Stadi DPI attivi")
        self.aj139_count.set_selected(5)
        self.aj139_active = _combo([f"Stadio {n}" for n in range(1, 7)])
        self.aj139_active.set_title("Stadio attivo")
        aj139_group.add(self.aj139_count)
        aj139_group.add(self.aj139_active)
        self.aj139_spins: list[Adw.SpinRow] = []
        for index in range(6):
            row = Adw.SpinRow.new_with_range(50, 26000, 50)
            row.set_title(f"Stadio {index + 1}")
            row.set_value(400 * (index + 1))
            aj139_group.add(row)
            self.aj139_spins.append(row)
        aj139_apply = Gtk.Button(label="Scrivi DPI")
        aj139_apply.add_css_class("suggested-action")
        aj139_apply.set_halign(Gtk.Align.END)
        aj139_apply.connect("clicked", lambda *_: self._apply_aj139_dpi())
        aj139_group.add(aj139_apply)
        aj139.append(aj139_group)
        self.stack.add_titled_with_icon(self._scroll(aj139), "aj139", "AJ139 V2 MC", "find-location-symbolic")

        lights = self._page_box()
        lgroup = Adw.PreferencesGroup(title="Illuminazione")
        self.light_mode = _combo([name for _, name in codec.LIGHT_MODES])
        self.light_mode.set_title("Modalità")
        self.light_brightness = Adw.SpinRow.new_with_range(0, 4, 1)
        self.light_brightness.set_title("Luminosità")
        self.light_speed = Adw.SpinRow.new_with_range(0, 4, 1)
        self.light_speed.set_title("Velocità")
        self.light_colour = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog())
        self.light_colour.set_rgba(_rgba(0, 255, 255))
        colour_row = Adw.ActionRow(title="Colore del modo fisso")
        colour_row.add_suffix(self.light_colour)
        lgroup.add(self.light_mode)
        lgroup.add(self.light_brightness)
        lgroup.add(self.light_speed)
        lgroup.add(colour_row)
        lapply = Gtk.Button(label="Scrivi illuminazione")
        lapply.add_css_class("suggested-action")
        lapply.set_halign(Gtk.Align.END)
        lapply.connect("clicked", lambda *_: self._apply_lighting())
        lgroup.add(lapply)
        lights.append(lgroup)
        self.stack.add_titled_with_icon(self._scroll(lights), "lights", "Luci", "display-brightness-symbolic")

        sensor = self._page_box()
        sgroup = Adw.PreferencesGroup(title="Sensore")
        self.lod = _combo(["1 mm", "2 mm"])
        self.lod.set_title("Distanza di sollevamento")
        self.lod.set_selected(1)
        self.motion = Adw.SwitchRow(title="Motion Sync")
        self.angle = Adw.SwitchRow(title="Angle Snap")
        sgroup.add(self.lod)
        sgroup.add(self.motion)
        sgroup.add(self.angle)
        sapply = Gtk.Button(label="Scrivi sensore")
        sapply.add_css_class("suggested-action")
        sapply.set_halign(Gtk.Align.END)
        sapply.connect("clicked", lambda *_: self._apply_sensor())
        sgroup.add(sapply)
        sensor.append(sgroup)

        pgroup = Adw.PreferencesGroup(title="Energia e debounce")
        self.rate = _combo([f"{hz} Hz" for hz, _ in codec.RATES[:4]])
        self.rate.set_title("Frequenza di rapporto")
        self.sleep = _combo([label for _, label in codec.SLEEP_OPTIONS])
        self.sleep.set_title("Spegnimento luci")
        self.wake = Adw.SwitchRow(title="Risveglio al movimento")
        self.lights_off = Adw.SwitchRow(title="Luci spente mentre si muove")
        self.debounce = Adw.SpinRow.new_with_range(0, 20, 1)
        self.debounce.set_title("Debounce pulsanti (ms)")
        self.debounce.set_value(8)
        for row in (self.rate, self.sleep, self.wake, self.lights_off, self.debounce):
            pgroup.add(row)
        papply = Gtk.Button(label="Scrivi energia e frequenza")
        papply.add_css_class("suggested-action")
        papply.set_halign(Gtk.Align.END)
        papply.connect("clicked", lambda *_: self._apply_power())
        pgroup.add(papply)
        sensor.append(pgroup)
        self.stack.add_titled_with_icon(self._scroll(sensor), "sensor", "Sensore", "preferences-system-symbolic")

        buttons = self._page_box()
        self.button_editors: list[ButtonEditors] = []
        functions = [
            "Pulsante mouse",
            "Rotella su",
            "Rotella giù",
            "Fuoco (ripeti il click)",
            "DPI in ciclo",
            "DPI avanti",
            "DPI indietro",
            "Tasto tastiera",
            "Tasto multimediale",
            "Macro su questo tasto",
            "Disattivato",
        ]
        bgroup = Adw.PreferencesGroup(
            title="Mappa pulsanti",
            description="Il mouse non rilegge la mappa. AJZ SfL scrive la tabella del driver e la tiene in questa finestra.",
        )
        for index, name in enumerate(codec.BUTTON_NAMES):
            block = Adw.PreferencesGroup(title=name)
            function = _combo(functions)
            function.set_title("Funzione")
            mouse = _combo([label for label, _ in MOUSE_MASKS])
            mouse.set_title("Quale pulsante")
            key = _combo([label for label, _ in HID_KEYS])
            key.set_title("Tasto")
            media = _combo([label for label, _ in MEDIA])
            media.set_title("Comando")
            ctrl = Gtk.CheckButton(label="Ctrl")
            shift = Gtk.CheckButton(label="Maiusc")
            alt = Gtk.CheckButton(label="Alt")
            super_key = Gtk.CheckButton(label="Super")
            mods = Gtk.Box(spacing=12)
            for item in (ctrl, shift, alt, super_key):
                mods.append(item)
            mod_row = Adw.ActionRow(title="Modificatori")
            mod_row.add_suffix(mods)
            fire_count = Adw.SpinRow.new_with_range(1, 255, 1)
            fire_count.set_title("Ripetizioni")
            fire_count.set_value(3)
            fire_gap = Adw.SpinRow.new_with_range(1, 255, 1)
            fire_gap.set_title("Intervallo")
            macro_mode = _combo(["Finché è premuto", "N volte", "Fino a un altro click"])
            macro_mode.set_title("Esecuzione macro")
            macro_loops = Adw.SpinRow.new_with_range(1, 255, 1)
            macro_loops.set_title("Volte")
            for row in (function, mouse, key, media, mod_row, fire_count, fire_gap, macro_mode, macro_loops):
                block.add(row)
            buttons.append(block)
            self.button_editors.append(
                ButtonEditors(function, mouse, key, media, ctrl, shift, alt, super_key, fire_count, fire_gap, macro_mode, macro_loops)
            )
            if index < 5:
                function.set_selected(0)
                mouse.set_selected(index)
            else:
                function.set_selected(4)
        bapply = Gtk.Button(label="Scrivi mappa pulsanti")
        bapply.add_css_class("suggested-action")
        bapply.set_halign(Gtk.Align.END)
        bapply.connect("clicked", lambda *_: self._apply_buttons())
        bgroup.add(bapply)
        buttons.append(bgroup)

        mgroup = Adw.PreferencesGroup(
            title="Macro",
            description="Un evento è pressione o rilascio, poi la pausa in millisecondi. La macro si lega al tasto scelto qui e nella mappa.",
        )
        self.macro_slot = _combo(list(codec.BUTTON_NAMES))
        self.macro_slot.set_title("Tasto a cui legare la macro")
        self.macro_text = Gtk.TextView()
        self.macro_text.set_monospace(True)
        self.macro_text.set_left_margin(8)
        self.macro_text.set_top_margin(8)
        self.macro_text.get_buffer().set_text(
            "# tipo codice pausa_ms\n"
            "# tipi: keydown keyup mousedown mouseup moddown modup\n"
            "# esempio: Ctrl+C\n"
            "moddown 0x01 30\n"
            "keydown 0x06 30\n"
            "keyup 0x06 30\n"
            "modup 0x01 30\n"
        )
        macro_scroll = Gtk.ScrolledWindow()
        macro_scroll.set_min_content_height(180)
        macro_scroll.set_child(self.macro_text)
        mgroup.add(self.macro_slot)
        mgroup.add(macro_scroll)
        mapply = Gtk.Button(label="Carica macro sul mouse")
        mapply.add_css_class("suggested-action")
        mapply.set_halign(Gtk.Align.END)
        mapply.connect("clicked", lambda *_: self._apply_macro())
        mgroup.add(mapply)
        buttons.append(mgroup)
        self.stack.add_titled_with_icon(self._scroll(buttons), "buttons", "Tasti", "input-keyboard-symbolic")

        reset = self._page_box()
        rgroup = Adw.PreferencesGroup(title="Ripristino")
        for label, kind in (
            ("Frequenza di fabbrica", "rate"),
            ("Luci di fabbrica", "lighting"),
            ("Ripristino completo", "factory"),
        ):
            button = Gtk.Button(label=label)
            if kind == "factory":
                button.add_css_class("destructive-action")
            button.set_halign(Gtk.Align.START)
            button.connect("clicked", lambda _, k=kind: self._confirm_reset(k))
            row = Adw.ActionRow(title=label)
            row.add_suffix(button)
            rgroup.add(row)
        reset.append(rgroup)
        self.stack.add_titled_with_icon(self._scroll(reset), "reset", "Ripristino", "edit-undo-symbolic")

    def _build_keyboard_pages(self) -> None:
        page = self._page_box()
        group = Adw.PreferencesGroup(
            title="Luci tastiera",
            description=(
                "Vale per le tastiere AJAZZ con pagina HID FF13, la stessa sequenza del driver "
                "di AK820 Pro e AK870. I numeri 0–19 sono l'ordine del software ufficiale; "
                "0 è spento. Mappa, macro e schermo non si toccano."
            ),
        )
        self.k_mode = _combo([name for _, name in keyboard_sonix.LIGHT_MODES])
        self.k_mode.set_title("Modalità")
        self.k_colour = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog())
        self.k_colour.set_rgba(_rgba(255, 0, 64))
        colour_row = Adw.ActionRow(title="Colore")
        colour_row.add_suffix(self.k_colour)
        self.k_rainbow = Adw.SwitchRow(title="Arcobaleno")
        self.k_brightness = Adw.SpinRow.new_with_range(0, 5, 1)
        self.k_brightness.set_title("Luminosità")
        self.k_brightness.set_value(4)
        self.k_speed = Adw.SpinRow.new_with_range(0, 5, 1)
        self.k_speed.set_title("Velocità")
        self.k_speed.set_value(2)
        self.k_direction = Adw.SpinRow.new_with_range(0, 3, 1)
        self.k_direction.set_title("Direzione")
        for row in (self.k_mode, colour_row, self.k_rainbow, self.k_brightness, self.k_speed, self.k_direction):
            group.add(row)
        apply = Gtk.Button(label="Scrivi luci")
        apply.add_css_class("suggested-action")
        apply.set_halign(Gtk.Align.END)
        apply.connect("clicked", lambda *_: self._apply_keyboard())
        group.add(apply)
        page.append(group)
        self.stack.add_titled_with_icon(self._scroll(page), "klights", "Luci tastiera", "display-brightness-symbolic")

    def _show_only(self, *names: str) -> None:
        visible = set(names)
        for page in list(self.stack.get_pages()):
            name = page.get_name()
            child = page.get_child()
            show = name in visible
            child.set_visible(show)
            page.set_visible(show)
        if names:
            self.stack.set_visible_child_name(names[0])

    def reload(self) -> None:
        self._devices = scan()
        selected = self.device_list.get_selected_row()
        previous = selected.get_index() if selected is not None else 0
        while (child := self.device_list.get_row_at_index(0)) is not None:
            self.device_list.remove(child)
        if not self._devices:
            empty = Adw.ActionRow(title="Nessun dispositivo AJAZZ")
            empty.set_subtitle("Collega tastiera o mouse, poi aggiorna")
            empty.set_sensitive(False)
            self.device_list.append(empty)
            self._show_only("empty")
            self.banner.set_revealed(False)
            return
        locked = [device for device in self._devices if device.config and not device.writable]
        if locked:
            self.banner.set_title("I dispositivi si vedono, ma il tuo utente non può scriverli. Installa le regole udev di AJZ SfL e ricollega.")
            self.banner.set_revealed(True)
        else:
            self.banner.set_revealed(False)
        for device in self._devices:
            row = Adw.ActionRow(title=device.name)
            kind = {
                "mouse-driverx": "Mouse, protocollo del driver ufficiale",
                "mouse-aj139-mc": "Mouse AJ139 V2 MC, protocollo DPI",
                "keyboard-sonix": "Tastiera, luci del driver Sonix",
                "ajazz": "AJAZZ riconosciuto, protocollo non ancora scrivibile",
            }[device.kind]
            row.set_subtitle(f"{device.id_text} · {kind}")
            self.device_list.append(row)
        if self._devices:
            self.device_list.select_row(self.device_list.get_row_at_index(min(previous, len(self._devices) - 1)))

    def _selected(self) -> FoundDevice | None:
        row = self.device_list.get_selected_row()
        if row is None:
            return None
        index = row.get_index()
        if index < 0 or index >= len(self._devices):
            return None
        return self._devices[index]

    def _on_row(self, _list, row) -> None:
        device = self._selected()
        if device is None:
            self._show_only("empty")
            return
        self._fill_info(device)
        if device.kind == "mouse-driverx":
            self._show_only("info", "dpi", "lights", "sensor", "buttons", "reset")
            self._load_mouse(device)
        elif device.kind == "mouse-aj139-mc":
            self._show_only("info", "aj139")
            self._load_aj139(device)
        elif device.kind == "keyboard-sonix":
            self._show_only("info", "klights")
        else:
            self._show_only("info")

    def _clear_box(self, box: Gtk.ListBox) -> None:
        while (child := box.get_row_at_index(0)) is not None:
            box.remove(child)

    def _info_row(self, title: str, subtitle: str) -> None:
        self.info_rows.append(Adw.ActionRow(title=title, subtitle=subtitle))

    def _fill_info(self, device: FoundDevice) -> None:
        self._clear_box(self.info_rows)
        self._info_row("Nome riportato", device.name)
        self._info_row("USB", device.id_text)
        labels = {
            "mouse-driverx": "Mouse della famiglia AJAZZ Driver (X). DPI, frequenza, luci, sensore, energia, tasti e macro sono i comandi del software ufficiale.",
            "mouse-aj139-mc": "AJAZZ AJ139 V2 MC. AJZ SfL può leggere e modificare gli stadi DPI; le altre impostazioni vengono preservate.",
            "keyboard-sonix": "Tastiera AJAZZ con il canale luci documentato (pagina FF13). Si scrivono effetto, colore, luminosità, velocità e direzione.",
            "ajazz": "Il nome è AJAZZ, ma questo chip non usa i protocolli che AJZ SfL sa scrivere. Non viene inviato nessun comando, per non corrompere il profilo salvato nel dispositivo.",
        }
        self._info_row("Cosa puoi cambiare", labels[device.kind])
        if device.kind == "mouse-driverx":
            self._info_row(
                "Modelli di questa famiglia",
                ", ".join(DRIVERX_MODELS) + ". Il mouse dice lui il proprio codice (per esempio M179): diversi modelli condividono lo stesso USB ID.",
            )
        elif device.kind == "mouse-aj139-mc":
            self._info_row("Modello", "AJAZZ AJ139 V2 MC")
        for iface in device.interfaces:
            pages = " ".join(f"{page:04x}" for page in iface.usage_pages) or "—"
            access = "scrivibile" if iface.writable else "solo il kernel può scriverlo"
            uniq = f" · {iface.uniq}" if iface.uniq else ""
            self._info_row(iface.hidraw, f"{iface.interface} · pagine {pages} · {access}{uniq}")

    def _toast(self, text: str) -> None:
        self.toast.add_toast(Adw.Toast(title=text, timeout=4))

    def _guard(self) -> FoundDevice | None:
        if self._busy:
            self._toast("C'è già un comando in corso")
            return None
        device = self._selected()
        if device is None or device.config is None:
            self._toast("Nessun dispositivo selezionato")
            return None
        if not device.writable:
            self._toast("Permesso negato su hidraw. Servono le regole udev, poi scollega e ricollega.")
            return None
        return device

    def _work(self, fn, ok_text: str, done=None) -> None:
        self._busy = True

        def run() -> None:
            try:
                result = fn()
            except Exception as exc:
                GLib.idle_add(self._finish, str(exc), None)
                return
            GLib.idle_add(self._finish, ok_text, (done, result) if done else None)

        threading.Thread(target=run, daemon=True).start()

    def _finish(self, message: str, follow) -> bool:
        self._busy = False
        self._toast(message)
        if follow is not None:
            callback, result = follow
            callback(result)
        return False

    def _load_mouse(self, device: FoundDevice) -> None:
        if not device.writable or device.config is None:
            return
        path = device.config.path

        def fn():
            with MouseSession(path) as session:
                return session.refresh()

        def done(state: dict) -> None:
            self._mouse_state = state
            info = state["info"]
            self._fill_info(device)
            link = "in linea" if info["online"] else "in standby o non in portata"
            battery = f"{info['battery']} %"
            if info["charging"]:
                battery += ", in carica"
            fw = info["firmware"]
            self._info_row("Identificativo letto dal mouse", info["id"] or "—")
            self._info_row("Stato", link)
            self._info_row("Batteria", battery)
            self._info_row("Sensore", f"0x{info['sensor']:02x}")
            if fw != (0, 0):
                self._info_row("Firmware", f"{fw[0]:02x}.{fw[1]:02x}")
            if state.get("receiver"):
                self._info_row("Firmware ricevitore", state["receiver"])
            if not info["online"]:
                self._toast("Mouse in standby. Muovilo: da spento si legge la batteria, non le impostazioni.")
                return
            lo, hi = codec.sensor_range(info["sensor"])
            active, count, stages = state["dpi"]
            self.dpi_active.set_selected(active)
            self.dpi_count.set_selected(max(0, count - 1))
            for spin, value, colour, rgb in zip(self.dpi_spins, stages, self.dpi_colours, state["colours"]):
                spin.set_range(lo, hi)
                spin.set_value(value)
                colour.set_rgba(_rgba(*rgb))
            if state["rate"] is not None:
                options = codec.rates_for_capability(info["rate_capability"])
                self.rate.set_model(Gtk.StringList.new([f"{hz} Hz" for hz in options]))
                if state["rate"] in options:
                    self.rate.set_selected(options.index(state["rate"]))
            mode, brightness, speed = state["lighting"]
            if 0 <= mode < len(codec.LIGHT_MODES):
                self.light_mode.set_selected(mode)
            self.light_brightness.set_value(brightness)
            self.light_speed.set_value(speed)
            lod, motion, angle = state["sensor"]
            self.lod.set_selected(0 if lod == 1 else 1)
            self.motion.set_active(motion)
            self.angle.set_active(angle)
            sleep, wake, lights_off, debounce = state["power"]
            values = [item[0] for item in codec.SLEEP_OPTIONS]
            if sleep in values:
                self.sleep.set_selected(values.index(sleep))
            self.wake.set_active(wake)
            self.lights_off.set_active(lights_off)
            self.debounce.set_value(debounce)
            self._toast(f"Impostazioni lette da {info['id'] or device.name}")

        self._work(fn, "Lettura in corso", done)

    def _load_aj139(self, device: FoundDevice) -> None:
        if not device.writable or device.config is None:
            return
        path = device.config.path

        def fn():
            with Aj139Session(path) as session:
                return session.refresh()

        def done(state: dict) -> None:
            self._fill_info(device)
            count = state["count"]
            active = state["active"]
            self.aj139_count.set_selected(count - 1)
            self.aj139_active.set_selected(active - 1)
            for spin, value in zip(self.aj139_spins, state["stages"]):
                spin.set_value(value)
            self._info_row("Stato DPI", f"{count} stadi · attivo: {active}")
            self._toast("Impostazioni DPI lette da AJ139 V2 MC")

        self._work(fn, "Lettura AJ139 V2 MC in corso", done)

    def _session_call(self, fn, ok_text: str, done=None) -> None:
        device = self._guard()
        if device is None or device.config is None:
            return
        path = device.config.path

        def wrapped():
            with MouseSession(path) as session:
                return fn(session)

        self._work(wrapped, ok_text, done)

    def _apply_dpi(self) -> None:
        info = self._mouse_state.get("info")
        if not info:
            self._toast("Prima serve una lettura del mouse")
            return
        sensor = info["sensor"]
        stages = [int(spin.get_value()) for spin in self.dpi_spins]
        colours = [_from_rgba(button.get_rgba()) for button in self.dpi_colours]
        active = self.dpi_active.get_selected()
        count = self.dpi_count.get_selected() + 1

        def fn(session: MouseSession):
            dpi = session.apply_dpi(sensor, stages, active, count)
            read_colours = session.apply_colours(colours)
            return dpi, read_colours

        def done(result) -> None:
            (active_r, count_r, stages_r), colours_r = result
            self.dpi_active.set_selected(active_r)
            self.dpi_count.set_selected(max(0, count_r - 1))
            for spin, value in zip(self.dpi_spins, stages_r):
                spin.set_value(value)
            for button, rgb in zip(self.dpi_colours, colours_r):
                button.set_rgba(_rgba(*rgb))

        self._session_call(fn, "DPI scritti e riletti dal mouse", done)

    def _apply_aj139_dpi(self) -> None:
        device = self._guard()
        if device is None or device.kind != "mouse-aj139-mc" or device.config is None:
            return
        path = device.config.path
        stages = [int(spin.get_value()) for spin in self.aj139_spins]
        count = self.aj139_count.get_selected() + 1
        active = min(self.aj139_active.get_selected() + 1, count)

        def fn():
            with Aj139Session(path) as session:
                return session.apply_dpi(stages, active, count)

        def done(state: dict) -> None:
            self.aj139_count.set_selected(state["count"] - 1)
            self.aj139_active.set_selected(state["active"] - 1)
            for spin, value in zip(self.aj139_spins, state["stages"]):
                spin.set_value(value)

        self._work(fn, "DPI scritti e riletti da AJ139 V2 MC", done)

    def _apply_lighting(self) -> None:
        mode = self.light_mode.get_selected()
        previous = None
        if "lighting" in self._mouse_state:
            previous = self._mouse_state["lighting"][0]
        brightness = int(self.light_brightness.get_value())
        speed = int(self.light_speed.get_value())
        colour = _from_rgba(self.light_colour.get_rgba())

        def fn(session: MouseSession):
            return session.apply_lighting(mode, brightness, speed, colour, previous)

        def done(result) -> None:
            self._mouse_state["lighting"] = result
            mode_r, brightness_r, speed_r = result
            if 0 <= mode_r < len(codec.LIGHT_MODES):
                self.light_mode.set_selected(mode_r)
            self.light_brightness.set_value(brightness_r)
            self.light_speed.set_value(speed_r)

        self._session_call(fn, "Luci scritte e rilette", done)

    def _apply_sensor(self) -> None:
        lod = 1 if self.lod.get_selected() == 0 else 2
        motion = self.motion.get_active()
        angle = self.angle.get_active()

        def fn(session: MouseSession):
            return session.apply_sensor(lod, motion, angle)

        def done(result) -> None:
            lod_r, motion_r, angle_r = result
            self.lod.set_selected(0 if lod_r == 1 else 1)
            self.motion.set_active(motion_r)
            self.angle.set_active(angle_r)

        self._session_call(fn, "Sensore scritto e riletto", done)

    def _apply_power(self) -> None:
        info = self._mouse_state.get("info") or {}
        options = codec.rates_for_capability(info.get("rate_capability", 0))
        index = self.rate.get_selected()
        hz = options[index] if 0 <= index < len(options) else options[0]
        sleep = codec.SLEEP_OPTIONS[self.sleep.get_selected()][0]

        def fn(session: MouseSession):
            rate = session.apply_rate(hz)
            power = session.apply_power(
                sleep,
                self.wake.get_active(),
                self.lights_off.get_active(),
                int(self.debounce.get_value()),
            )
            return rate, power

        def done(result) -> None:
            rate, (sleep_r, wake, lights_off, debounce) = result
            if rate in options:
                self.rate.set_selected(options.index(rate))
            values = [item[0] for item in codec.SLEEP_OPTIONS]
            if sleep_r in values:
                self.sleep.set_selected(values.index(sleep_r))
            self.wake.set_active(wake)
            self.lights_off.set_active(lights_off)
            self.debounce.set_value(debounce)

        self._session_call(fn, "Energia e frequenza scritte e rilette", done)

    def _button_bytes(self) -> bytes:
        blob = bytearray()
        for index, editor in enumerate(self.button_editors):
            choice = editor.function.get_selected()
            if choice == 0:
                mask = MOUSE_MASKS[editor.mouse.get_selected()][1]
                blob += bytes((0x10, mask, 0x00))
            elif choice == 1:
                blob += bytes((0x20, 0x01, 0x00))
            elif choice == 2:
                blob += bytes((0x20, 0xFF, 0x00))
            elif choice == 3:
                blob += bytes((0x30, int(editor.fire_count.get_value()), int(editor.fire_gap.get_value())))
            elif choice == 4:
                blob += bytes((0x40, 0x01, 0x00))
            elif choice == 5:
                blob += bytes((0x40, 0x02, 0x00))
            elif choice == 6:
                blob += bytes((0x40, 0x03, 0x00))
            elif choice == 7:
                mods = 0
                if editor.ctrl.get_active():
                    mods |= 0x01
                if editor.shift.get_active():
                    mods |= 0x02
                if editor.alt.get_active():
                    mods |= 0x04
                if editor.super_key.get_active():
                    mods |= 0x08
                usage = HID_KEYS[editor.key.get_selected()][1]
                blob += bytes((0x70, mods, usage))
            elif choice == 8:
                code = MEDIA[editor.media.get_selected()][1]
                blob += bytes((0x80, code & 0xFF, (code >> 8) & 0xFF))
            elif choice == 9:
                mode = (0x10, 0x20, 0x40)[editor.macro_mode.get_selected()]
                loops = int(editor.macro_loops.get_value()) if mode == 0x20 else 0x01
                blob += bytes((0x90, (index & 0x0F) | mode, loops))
            else:
                blob += bytes((0x60, 0x00, 0x00))
        return bytes(blob)

    def _apply_buttons(self) -> None:
        mapping = self._button_bytes()

        def fn(session: MouseSession):
            session.apply_buttons(mapping)
            return None

        self._session_call(fn, "Mappa pulsanti scritta. Il mouse non la rilegge: è il limite del driver ufficiale.")

    def _parse_macro(self) -> list[tuple[int, int, int]]:
        kinds = {
            "mousedown": 0x10,
            "mouseup": 0x90,
            "keydown": 0x30,
            "keyup": 0xB0,
            "moddown": 0x20,
            "modup": 0xA0,
        }
        start, end = self.macro_text.get_buffer().get_bounds()
        text = self.macro_text.get_buffer().get_text(start, end, False)
        events = []
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 3 or parts[0] not in kinds:
                raise HidError(f"riga macro non valida: {line}")
            events.append((kinds[parts[0]], int(parts[1], 0), int(parts[2], 0)))
        if not events:
            raise HidError("la macro è vuota")
        return events

    def _apply_macro(self) -> None:
        try:
            events = self._parse_macro()
        except (HidError, ValueError) as exc:
            self._toast(str(exc))
            return
        slot = self.macro_slot.get_selected()

        def fn(session: MouseSession):
            session.apply_macro(slot, events)
            return None

        self._session_call(fn, "Macro caricata sul tasto scelto")

    def _confirm_reset(self, kind: str) -> None:
        titles = {
            "rate": "Ripristinare la frequenza?",
            "lighting": "Ripristinare le luci?",
            "factory": "Ripristinare tutto il mouse?",
        }
        dialog = Adw.AlertDialog(
            heading=titles[kind],
            body="Il comando è quello del software ufficiale. Poi AJZ SfL rilegge il mouse.",
        )
        dialog.add_response("cancel", "Annulla")
        dialog.add_response("ok", "Ripristina")
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _, response: self._reset(kind) if response == "ok" else None)
        dialog.present(self)

    def _reset(self, kind: str) -> None:
        def fn(session: MouseSession):
            return session.reset(kind)

        def done(state) -> None:
            self._mouse_state = state
            device = self._selected()
            if device is not None:
                self._load_mouse(device)

        self._session_call(fn, "Ripristino eseguito", done)

    def _apply_keyboard(self) -> None:
        device = self._guard()
        if device is None or device.kind != "keyboard-sonix" or device.config is None:
            return
        path = device.config.path
        mode = self.k_mode.get_selected()
        red, green, blue = _from_rgba(self.k_colour.get_rgba())
        rainbow = self.k_rainbow.get_active()
        brightness = int(self.k_brightness.get_value())
        speed = int(self.k_speed.get_value())
        direction = int(self.k_direction.get_value())

        def fn():
            keyboard_sonix.set_lighting(path, mode, red, green, blue, rainbow, brightness, speed, direction)
            return None

        self._work(fn, "Luci inviate. Se la sessione non si apre, non parte nessun altro pacchetto.")

    def _open_preferences(self, *_args) -> None:
        themes = self.appearance.refresh_available_themes()
        choices = [AUTO_THEME, *themes]
        labels = ["Automatico"] + [
            f"{theme} (GTK4)" if theme == DEFAULT_THEME else theme for theme in themes
        ]
        dialog = Adw.PreferencesDialog()
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(
            title="Aspetto",
            description="Automatico segue il tema del desktop. Gli altri temi devono essere installati e compatibili con GTK4.",
        )
        row = _combo(labels)
        row.set_title("Tema")
        selected = choices.index(self.appearance.preference) if self.appearance.preference in choices else 0
        row.set_selected(selected)
        row.connect("notify::selected", self._on_theme_selected, choices)
        group.add(row)
        page.add(group)
        dialog.add(page)
        self._preferences_dialog = dialog
        dialog.present(self)

    def _on_theme_selected(self, row: Adw.ComboRow, _property, choices: list[str]) -> None:
        selected = row.get_selected()
        if selected < len(choices):
            self.appearance.set_preference(choices[selected])

    def _about(self, *_args) -> None:
        dialog = Adw.AboutDialog()
        dialog.set_application_name("AJZ SfL")
        dialog.set_application_icon("com.ajzsfl.AJZSfL")
        dialog.set_version("0.1.0")
        dialog.set_comments("AJAZZ SfL. Configuratore Linux per mouse e tastiere AJAZZ. Non è il software ufficiale.")
        dialog.set_developers(["AJZ SfL"])
        dialog.set_license_type(Gtk.License.GPL_3_0)
        dialog.present(self)


class AjzApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id="com.ajzsfl.AJZSfL")

    def do_activate(self) -> None:
        window = self.props.active_window
        if window is None:
            window = MainWindow(self)
        window.present()

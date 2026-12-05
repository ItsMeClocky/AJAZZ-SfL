# AJZ SfL

**AJAZZ SfL** è un configuratore Linux non ufficiale per alcune periferiche AJAZZ. Offre un'interfaccia GTK 4/libadwaita e non invia comandi a dispositivi il cui protocollo non è identificato.

## Funzioni attuali

- Rilevamento dei dispositivi HID collegati e delle interfacce scrivibili.
- Aspetto automatico dal tema del desktop o selezione dei temi GTK4 installati.
- Mouse compatibili con il protocollo AJAZZ Driver (X): DPI, colori degli stadi, frequenza, illuminazione, sensore, risparmio energetico, mappa dei pulsanti, macro e ripristini.
- AJAZZ AJ139 V2 MC via USB o ricevitore 2.4 GHz: lettura e modifica dei sei stadi DPI, mantenendo intatte le altre impostazioni.
- Tastiere AJAZZ che espongono la pagina HID `0xFF13`: impostazioni di illuminazione.
- Modalità CLI `--list` e controllo UI `--self-test`.

La compatibilità non è determinata dal solo nome commerciale o dall'anno di uscita. Molti modelli condividono identificativi USB ma usano firmware e protocolli diversi. Le periferiche riconosciute ma non supportate sono mostrate in sola lettura. Non sono implementati aggiornamenti firmware né tutte le funzioni del software Windows; aggiungere supporto a una nuova famiglia richiede identificare e verificare il suo protocollo.

## Avvio

Dipendenze runtime: Python 3, PyGObject, GTK 4 e libadwaita. Sulle distribuzioni Debian/Ubuntu:

```sh
sudo apt install python3 python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
python3 -m ajz_sfl
```

Elenca i dispositivi rilevati senza aprire la GUI:

```sh
python3 -m ajz_sfl --list
```

Per scrivere sul dispositivo l'utente deve avere accesso al relativo nodo `hidraw`. L'installazione di sistema applica la regola udev inclusa; poi scollegare e ricollegare la periferica:

```sh
sudo ./install.sh
```

L'installazione utente (`./install.sh`) non richiede privilegi root, ma la regola udev va comunque installata separatamente per poter modificare le impostazioni.

## Test

```sh
python3 -m unittest discover -s tests -v
python3 -m ajz_sfl --self-test
```

Il test GUI richiede una sessione grafica GTK valida.

## Packaging

- **DEB**: `sh packaging/build-deb.sh` (richiede `dpkg-deb`).
- **RPM**: `sh packaging/build-rpm.sh` (richiede `rpmbuild`).
- **Flatpak**: `sh packaging/build-flatpak.sh` (richiede `flatpak-builder`, `flatpak` e runtime GNOME 50 installato).
- **AppImage**: non è ancora fornito; manca un runtime portabile verificato per GTK 4/libadwaita e PyGObject.

I comandi producono artefatti in `dist/`. I pacchetti devono essere costruiti e verificati per la distribuzione di destinazione.

## Licenza e marchi

AJZ SfL non è affiliato ad AJAZZ. I nomi e i marchi dei dispositivi appartengono ai rispettivi titolari.

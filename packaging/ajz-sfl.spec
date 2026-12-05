Name:           ajz-sfl
Version:        0.1.0
Release:        1%{?dist}
Summary:        AJAZZ SfL
License:        GPL-3.0-or-later
URL:            https://github.com/ItsMeClocky/AJAZZ-SfL
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
Requires:       python3
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita

%description
AJAZZ SfL. Configuratore Linux per mouse e tastiere AJAZZ.
Non è il software ufficiale AJAZZ.

%prep
%setup -q -n %{name}-%{version}

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}/usr/lib/ajz-sfl
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/icons/hicolor/scalable/apps
mkdir -p %{buildroot}/usr/share/metainfo
mkdir -p %{buildroot}/usr/lib/udev/rules.d
cp -a ajz_sfl %{buildroot}/usr/lib/ajz-sfl/ajz_sfl
install -m 0755 data/ajz-sfl %{buildroot}/usr/bin/ajz-sfl
install -m 0644 data/com.ajzsfl.AJZSfL.desktop %{buildroot}/usr/share/applications/com.ajzsfl.AJZSfL.desktop
install -m 0644 data/com.ajzsfl.AJZSfL.svg %{buildroot}/usr/share/icons/hicolor/scalable/apps/com.ajzsfl.AJZSfL.svg
install -m 0644 data/com.ajzsfl.AJZSfL.metainfo.xml %{buildroot}/usr/share/metainfo/com.ajzsfl.AJZSfL.metainfo.xml
install -m 0644 data/60-ajz-sfl.rules %{buildroot}/usr/lib/udev/rules.d/60-ajz-sfl.rules

%files
/usr/bin/ajz-sfl
/usr/lib/ajz-sfl/ajz_sfl
/usr/share/applications/com.ajzsfl.AJZSfL.desktop
/usr/share/icons/hicolor/scalable/apps/com.ajzsfl.AJZSfL.svg
/usr/share/metainfo/com.ajzsfl.AJZSfL.metainfo.xml
/usr/lib/udev/rules.d/60-ajz-sfl.rules

%post
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules || :
    udevadm trigger --subsystem-match=hidraw || :
fi

%changelog
* Sat Dec 05 2026 AJZ SfL <ajz-sfl@localhost> - 0.1.0-1
- Prima versione.

#!/usr/bin/env bash
# Release workstation only. The two supplied images are copied into each package.
set -euo pipefail
umask 022
[[ $# == 3 ]] || { echo "Uso: packages.sh exportacion-docker.tar Fedora-Cloud.qcow2 directorio-de-salida" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
sandbox=$(realpath "$1")
base=$(realpath "$2")
mkdir -p "$3"
out=$(realpath "$3")
for suffix in deb rpm exe pkg.tar.zst; do
    if compgen -G "$out/*.$suffix" >/dev/null; then echo "Usa un directorio de salida nuevo." >&2; exit 2; fi
done
expected=50bdc5e70f6a24f540932d15411c1c6ae9fcfa40fb990d876d83c5cc823b2ad0
printf '%s  %s\n' "$expected" "$base" | sha256sum --check --status
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
python3 "$here/build-seed.py" "$sandbox" "$work/seed.iso"
ln -s "$base" fedora.qcow2
cp "$here"/{setup.nsi,launch.nsi} .
makensis -V2 launch.nsi
makensis -V2 setup.nsi
tree="$work/linux"
install -Dm755 "$here/start-linux" "$tree/usr/bin/timba-portable"
install -Dm644 "$here/timba.desktop" "$tree/usr/share/applications/timba.desktop"
mkdir -p "$tree/usr/share/timba-portable" "$tree/DEBIAN"
cp -L fedora.qcow2 seed.iso "$tree/usr/share/timba-portable/"
cat >"$tree/DEBIAN/control" <<'CONTROL'
Package: timba-portable
Version: 1.0-1
Architecture: amd64
Maintainer: Timba y Desarrollo
Depends: qemu-system-x86, qemu-system-gui, qemu-utils, zenity, util-linux
Description: Entorno Fedora aislado para la fábrica de software Timba
CONTROL
dpkg-deb --root-owner-group -Znone --build "$tree" Timba-Linux-amd64.deb
mkdir -p "$work/rpm"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
cat >"$work/rpm/SPECS/timba.spec" <<SPEC
Name: timba-portable
Version: 1.0
Release: 1
Summary: Entorno Fedora aislado para Timba
License: LicenseRef-Timba
Requires: (qemu-system-x86 or qemu-x86), /usr/bin/qemu-img, qemu-ui-gtk, zenity, util-linux
%description
Fábrica local de software Timba.
%install
mkdir -p %{buildroot}
cp -a "$tree/usr" %{buildroot}/
%files
/usr/bin/timba-portable
/usr/share/timba-portable
/usr/share/applications/timba.desktop
SPEC
mkdir -p "$work/rpm/tmp" "$work/rpm/db"
rpmbuild --define "_topdir $work/rpm" --define "_tmppath $work/rpm/tmp" --define "_dbpath $work/rpm/db" --define '_binary_payload w0.ufdio' -bb "$work/rpm/SPECS/timba.spec"
cp rpm/RPMS/x86_64/*.rpm Timba-Fedora-openSUSE-x86_64.rpm
cat >"$tree/.PKGINFO" <<ARCH
pkgname = timba-portable
pkgbase = timba-portable
pkgver = 1.0-1
pkgdesc = Entorno Fedora aislado para la fábrica Timba
arch = x86_64
size = $(du -sb "$tree/usr" | cut -f1)
builddate = $(date +%s)
depend = qemu-desktop
depend = zenity
depend = util-linux
ARCH
bsdtar --format=mtree --options='!all,type,mode,size,sha256digest' -cf - -C "$tree" .PKGINFO usr | gzip -n >"$tree/.MTREE"
tar --owner=0 --group=0 -C "$tree" -cf - .PKGINFO .MTREE usr | zstd -q -T2 -1 -o Timba-Arch-Manjaro-x86_64.pkg.tar.zst
sha256sum Timba-* > SHA256SUMS
cp Timba-* SHA256SUMS "$out/"

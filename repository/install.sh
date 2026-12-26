#!/bin/sh
# Add the Singularity repository to this system and install the desktop.
set -eu
site=https://singularityos-lab.github.io/packaging
packages=https://github.com/singularityos-lab/packaging/releases/download
[ "$(id -u)" = 0 ] || { echo "run this as root" >&2; exit 1; }
fetch() {
    if command -v curl >/dev/null; then curl -fsSL "$1" -o "$2"; else xbps-fetch -o "$2" "$1"; fi
}
. /etc/os-release
case " $ID ${ID_LIKE:-} " in
    *" solus "*)
        export PYTHONIOENCODING=utf-8
        eopkg add-repo Singularity "$packages/solus/eopkg-index.xml.xz"
        eopkg install -y singularity-desktop
        ;;
    *" arch "*)
        fetch "$site/singularity.asc" /tmp/singularity.asc
        pacman-key --add /tmp/singularity.asc
        pacman-key --lsign-key 37A15C7E45B823911FCB3DB11C8DAC43A15DE1C8
        rm /tmp/singularity.asc
        grep -q '^\[singularity\]' /etc/pacman.conf ||
            printf '\n[singularity]\nServer = %s\n' "$packages/archlinux" >> /etc/pacman.conf
        pacman -Syu --noconfirm singularity-desktop
        ;;
    *" void "*)
        fetch "$site/singularity-void.plist" /var/db/xbps/keys/42:92:6d:30:04:39:a5:6e:91:5e:e6:ae:7e:26:09:db.plist
        echo "repository=$packages/void" > /etc/xbps.d/singularity.conf
        xbps-install -Syu xbps
        xbps-install -Syu
        xbps-install -y singularity-desktop
        ;;
    *" suse "* | *" opensuse "*)
        fetch "$site/singularity-opensuse.repo" /etc/zypp/repos.d/singularity.repo
        zypper --non-interactive --gpg-auto-import-keys install --recommends singularity-desktop
        ;;
    *" fedora "*)
        fetch "$site/singularity-fedora.repo" /etc/yum.repos.d/singularity.repo
        dnf install -y --setopt=install_weak_deps=True singularity-desktop
        ;;
    *" debian "* | *" ubuntu "*)
        mkdir -p /etc/apt/keyrings
        fetch "$site/singularity.asc" /etc/apt/keyrings/singularity.asc
        fetch "$site/singularity.sources" /etc/apt/sources.list.d/singularity.sources
        apt-get update
        DEBIAN_FRONTEND=noninteractive apt-get install -y --install-recommends singularity-desktop
        ;;
    *)
        echo "$PRETTY_NAME: no packages for this distribution" >&2
        exit 1
        ;;
esac

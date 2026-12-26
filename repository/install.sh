#!/bin/sh
# Add the Sinty repository to this system and install the desktop.
# SINTY_ACCEPT_RC=1 accepts the notice below without asking.
set -eu
site=https://singularityos-lab.github.io/packaging
packages=https://github.com/singularityos-lab/packaging/releases/download
[ "$(id -u)" = 0 ] || { echo "run this as root" >&2; exit 1; }
fetch() {
    if command -v curl >/dev/null; then curl -fsSL "$1" -o "$2"; else xbps-fetch -o "$2" "$1"; fi
}
. /etc/os-release
cat <<END

  Sinty Desktop is a release candidate.

  It is developed on Sinty OS and has had little testing on other systems.
  On $PRETTY_NAME it can be slower than it should, and some parts of the
  system may not work with it yet. Your current desktop stays installed.

  Report problems at https://github.com/singularityos-lab/singularity-desktop/issues

END
if [ "${SINTY_ACCEPT_RC:-}" != 1 ]; then
    if ! (: </dev/tty) 2>/dev/null; then
        echo "no terminal to ask on: set SINTY_ACCEPT_RC=1 to accept" >&2
        exit 1
    fi
    printf 'Install it? [y/N] ' >/dev/tty
    read -r answer </dev/tty || answer=
    case "$answer" in
        [yY] | [yY][eE][sS]) ;;
        *) echo "nothing was installed"; exit 1 ;;
    esac
fi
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

#!/bin/sh
# Prepare the login screen and start the services of the desktop. The working folder is the
# root of the system, which can be another one than the running one.
[ "$1" = post ] || exit 0
[ "$4" = no ] || exit 0
user=singularity-greeter
root() {
    if [ "$(pwd -P)" = / ]; then "$@"; else chroot . "$@"; fi
}
root getent passwd $user >/dev/null ||
    root useradd --system --user-group --home-dir /var/lib/$user --shell /usr/bin/nologin \
        --comment "Singularity login screen" $user
for group in video input; do
    root usermod --append --groups $group $user
done
root install -d -m750 -o $user -g $user /var/lib/$user
root install -d -m755 /var/lib/singularity

services=etc/runit/runsvdir/default
for manager in gdm lightdm sddm lxdm slim xdm emptty greetd; do
    [ -e "$services/$manager" ] || [ -L "$services/$manager" ] || continue
    echo "The login screen stays $manager: choose Singularity in the list of its sessions."
    login=$manager
done
for service in dbus elogind NetworkManager ${login:-singularity-greeter}; do
    [ -d "etc/sv/$service" ] && [ ! -L "$services/$service" ] && ln -s "/etc/sv/$service" "$services/"
done
# NetworkManager takes their place.
rm -f "$services/dhcpcd" "$services/wpa_supplicant"
exit 0

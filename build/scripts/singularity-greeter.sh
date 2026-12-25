#!/bin/sh
# Prepare the login screen, and use it when the system has none of its own.
command -v systemctl >/dev/null || exit 0
systemd-sysusers singularity-greeter.conf || true
systemd-tmpfiles --create singularity-greeter.conf || true
systemctl daemon-reload || true
current=/etc/systemd/system/display-manager.service
# Debian starts greetd with a text prompt as soon as it is installed.
if [ "$(basename "$(readlink "$current")")" = greetd.service ] \
        && grep -q '^command *=.*agreety' /etc/greetd/config.toml 2>/dev/null; then
    systemctl disable greetd.service || true
fi
if [ ! -e "$current" ] && [ ! -e /usr/lib/systemd/system/display-manager.service ]; then
    systemctl enable singularity-greeter.service || true
    systemctl set-default graphical.target || true
fi

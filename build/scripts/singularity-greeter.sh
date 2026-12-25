#!/bin/sh
# Prepare the login screen, and use it when the system has none.
command -v systemctl >/dev/null || exit 0
systemd-sysusers singularity-greeter.conf || true
systemd-tmpfiles --create singularity-greeter.conf || true
systemctl daemon-reload || true
if [ ! -e /etc/systemd/system/display-manager.service ]; then
    systemctl enable singularity-greeter.service || true
    systemctl set-default graphical.target || true
fi

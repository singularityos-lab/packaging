#!/bin/sh
# Settings shows the network through NetworkManager: start it where nothing else does the job.
command -v systemctl >/dev/null || exit 0
for service in NetworkManager systemd-networkd connman dhcpcd wicked networking; do
    systemctl is-enabled --quiet "$service.service" 2>/dev/null && exit 0
done
systemctl enable NetworkManager.service || true

#!/bin/bash
# fppd has stopped: stop syncing too. Doesn't wait.
systemctl --no-block stop fpp-plugin-syncthing.service 2>/dev/null
exit 0

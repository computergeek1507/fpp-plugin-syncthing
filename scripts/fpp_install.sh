#!/bin/bash
set -e
# Runs as root on install, update and Reinstall. Safe to run repeatedly.
# Installs but does not start anything: syncing is turned on from the plugin
# page.
BASEDIR=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/st_common.sh
. "${BASEDIR}/scripts/st_common.sh"

chmod +x "$BASEDIR"/scripts/*.sh "$BASEDIR"/scripts/*.py
MakeDataDir

# A player that is offline still gets the plugin page, which can retry this.
InstallSyncthing || true

cat > "$UNIT_FILE" <<EOF
# Written by ${REPO}; removed when the plugin is uninstalled.
# Not enabled at boot: scripts/postStart.sh starts it along with fppd.
[Unit]
Description=Syncthing for FPP (${REPO})
After=network.target
StartLimitIntervalSec=0

[Service]
User=fpp
Group=fpp
Environment="MEDIADIR=${MEDIADIR}" "LOGDIR=${LOGDIR}"
# Two threads at most, so hashing can't take every core of a Pi.
Environment=GOMAXPROCS=2 PYTHONUNBUFFERED=1
ExecStart=/usr/bin/python3 ${BASEDIR}/scripts/st_agent.py
Restart=on-failure
RestartSec=60
TimeoutStopSec=15
Nice=15
IOSchedulingClass=idle
CPUWeight=20
NoNewPrivileges=true
StandardOutput=null
StandardError=journal
EOF
systemctl daemon-reload

# After an update or Reinstall, carry on with the new version.
if pgrep -x fppd >/dev/null 2>&1; then
    StartIfEnabled || log "could not restart syncing"
fi
exit 0

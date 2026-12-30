#!/bin/bash
# Runs as root. Undoes everything this plugin set up outside its own folder,
# and is safe to run more than once. Synced files stay on the player.
BASEDIR=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/st_common.sh
. "${BASEDIR}/scripts/st_common.sh"

systemctl disable --now "${REPO}.service" 2>/dev/null || true
rm -f "$UNIT_FILE"
systemctl daemon-reload || true
rm -rf "/dev/shm/${REPO}"

# Reinstall (FPP 10.4+) is uninstall + install: keep the identity, the paired
# computers and the settings.
if [ "${FPP_PLUGIN_REINSTALL:-0}" = "1" ]; then
    log "uninstall for Reinstall: keeping settings and paired devices"
    exit 0
fi

# Backup mode's two files in the media folder, if they are ours.
if head -n1 "${MEDIADIR}/.stignore" 2>/dev/null | grep -q "Written by ${REPO}"; then
    rm -f "${MEDIADIR}/.stignore"
    rmdir "${MEDIADIR}/.stfolder" 2>/dev/null || true
fi

# On FPP 10+ the package manager removes declared packages itself; this is for
# the copy InstallSyncthing put there.
if [ -f "$DATADIR/installed-by-plugin" ]; then
    DEBIAN_FRONTEND=noninteractive apt-get remove -y syncthing >> "$PLUGIN_LOG" 2>&1 || true
fi

rm -rf "$DATADIR"
rm -f "$PLUGIN_CFG"
log "uninstalled"
exit 0

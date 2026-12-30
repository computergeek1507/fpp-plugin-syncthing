#!/bin/bash
# shellcheck shell=bash
# Shared by this plugin's shell scripts. Source it; don't run it.

: "${FPPDIR:=/opt/fpp}"
# shellcheck disable=SC1091
. "${FPPDIR}/scripts/common"     # MEDIADIR, LOGDIR

REPO=fpp-plugin-syncthing
: "${LOGDIR:=${MEDIADIR}/logs}"
PLUGIN_LOG="${LOGDIR}/plugin-${REPO}.log"
DATADIR="${MEDIADIR}/plugindata/${REPO}"
PLUGIN_CFG="${MEDIADIR}/config/plugin.${REPO}"
# shellcheck disable=SC2034
UNIT_FILE=/etc/systemd/system/${REPO}.service

log() {
    echo "$*"
    echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$PLUGIN_LOG"
    # The agent and the web page (user fpp) write to the same log.
    [ "$(id -u)" = "0" ] && chown fpp:fpp "$PLUGIN_LOG" 2>/dev/null
    return 0
}

# A value from config/plugin.fpp-plugin-syncthing (key = "value").
ReadSetting() {
    [ -f "$PLUGIN_CFG" ] || return 0
    sed -n "s/^$1[[:space:]]*=[[:space:]]*\"\{0,1\}\([^\"]*\)\"\{0,1\}[[:space:]]*$/\1/p" "$PLUGIN_CFG" | head -n1
}

MakeDataDir() {
    # plugindata/ itself is shared with other plugins and belongs to fpp too.
    [ -d "${MEDIADIR}/plugindata" ] || install -d -o fpp -g fpp "${MEDIADIR}/plugindata"
    [ -d "$DATADIR" ] || install -d -o fpp -g fpp "$DATADIR"
}

# The plugin only runs while fppd does.
StartIfEnabled() {
    [ "$(ReadSetting Enabled)" = "1" ] || return 0
    command -v syncthing >/dev/null 2>&1 || return 0
    systemctl --no-block restart "${REPO}.service"
}

# Installs Debian's syncthing package if it isn't there. FPP 10+ has already
# done it from pluginInfo.json's "dependencies"; FPP 9 ignores that block.
InstallSyncthing() {
    command -v syncthing >/dev/null 2>&1 && return 0
    log "installing the syncthing package"
    apt-get update >> "$PLUGIN_LOG" 2>&1 || log "apt-get update failed; trying the install anyway"
    if ! DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends syncthing >> "$PLUGIN_LOG" 2>&1; then
        log "ERROR: could not install syncthing (is the player online?). Retry from the plugin page."
        return 1
    fi
    MakeDataDir
    touch "$DATADIR/installed-by-plugin"
    chown -R fpp:fpp "$DATADIR"
}

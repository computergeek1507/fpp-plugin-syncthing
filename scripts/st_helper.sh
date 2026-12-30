#!/bin/bash
# The root-only steps behind the plugin page, run with sudo by api.php:
#   st_helper.sh start | stop | install
BASEDIR=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/st_common.sh
. "${BASEDIR}/scripts/st_common.sh"

case "$1" in
start)
    systemctl restart "${REPO}.service"
    ;;
stop)
    systemctl stop "${REPO}.service"
    rm -rf "/dev/shm/${REPO}"
    ;;
install)
    MakeDataDir
    if InstallSyncthing; then echo ok; else echo failed; fi > "$DATADIR/install.state.new"
    tail -n1 "$DATADIR/install.state.new" > "$DATADIR/install.state"
    rm -f "$DATADIR/install.state.new"
    chown fpp:fpp "$DATADIR" "$DATADIR/install.state"
    ;;
*)
    echo "usage: $0 start|stop|install" >&2
    exit 2
    ;;
esac

#!/bin/bash
# fppd has started: start syncing if it is turned on. Doesn't wait.
BASEDIR=$(cd "$(dirname "$0")/.." && pwd)
# shellcheck source=scripts/st_common.sh
. "${BASEDIR}/scripts/st_common.sh"
StartIfEnabled
exit 0

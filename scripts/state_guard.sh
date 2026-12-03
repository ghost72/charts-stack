#!/bin/sh
set -eu

if [ "$#" -lt 3 ]; then
    echo "State guard requires a mode, state directory and command." >&2
    exit 1
fi

mode=$1
state_dir=$2
shift 2

case "$mode" in
    rw|ro) ;;
    *) echo "Invalid state guard mode: $mode" >&2; exit 1 ;;
esac

if [ ! -r "$state_dir/.charts-state-ready" ] ||
   [ "$(cat "$state_dir/.charts-state-ready")" != "charts-state-layout-v1" ]; then
    echo "Shared state not migrated or marker invalid; see migration documentation." >&2
    exit 1
fi

if [ "$mode" = rw ]; then
    if ! probe=$(umask 077; mktemp "$state_dir/.charts-state-probe.XXXXXXXX"); then
        echo "Shared state is not writable: $state_dir" >&2
        exit 1
    fi
    if ! rm -- "$probe"; then
        echo "Could not remove state write probe: $probe" >&2
        exit 1
    fi
fi

exec "$@"

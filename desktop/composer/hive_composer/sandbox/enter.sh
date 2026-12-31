#!/bin/sh
# enter.sh VIEW EVENTS COMMAND...: runs the command where this scope is the top of the control groups, then writes to
# EVENTS what the limits of memory and processes did.
# gVisor writes its limits from the top down, and a normal user may only write below the own scope.
set -eu
view=$1
events=$2
shift 2
mount -t cgroup2 none "$view"
mount --bind "$view" /sys/fs/cgroup
# A group that holds processes may not hand limits on to groups below it, so everything here moves one down.
mkdir -p /sys/fs/cgroup/start
for process in $(cat /sys/fs/cgroup/cgroup.procs); do
    echo "$process" >/sys/fs/cgroup/start/cgroup.procs 2>/dev/null || true # the cat above is gone already
done
code=0
"$@" || code=$?
cat /sys/fs/cgroup/memory.events >"$events"
sed "s/^/pids_/" /sys/fs/cgroup/pids.events >>"$events"
exit "$code"

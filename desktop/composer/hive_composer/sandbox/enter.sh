#!/bin/sh
# enter.sh VIEW EVENTS OUT PACKED OUT_MB OUT_FILES COMMAND...: runs the command where this scope is the top of the control
# groups and OUT is a small file system of its own. Then it writes to EVENTS what the limits of memory and processes did,
# and to PACKED what lies in OUT. OUT itself is gone with this program, whatever the job left there.
# gVisor writes its limits from the top down, and a normal user may only write below the own scope.
set -eu
view=$1
events=$2
out=$3
packed=$4
out_mb=$5
out_files=$6
shift 6
mount -t cgroup2 none "$view"
mount --bind "$view" /sys/fs/cgroup
mount -t tmpfs -o "size=${out_mb}m,nr_inodes=$((out_files * 2)),nosuid,nodev" none "$out"
# A group that holds processes may not hand limits on to groups below it, so everything here moves one down.
mkdir -p /sys/fs/cgroup/start
for process in $(cat /sys/fs/cgroup/cgroup.procs); do
    echo "$process" >/sys/fs/cgroup/start/cgroup.procs 2>/dev/null || true # the cat above is gone already
done
code=0
"$@" || code=$?
cat /sys/fs/cgroup/memory.events >"$events"
sed "s/^/pids_/" /sys/fs/cgroup/pids.events >>"$events"
# A file with holes looks larger than it is, so the size is limited here once more.
(cd "$out" && find . -mindepth 1 -maxdepth 1 -print0 | tar --create --null --no-recursion --files-from=-) |
    head -c "$(((out_mb + 4) * 1048576))" >"$packed"
exit "$code"

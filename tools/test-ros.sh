#!/usr/bin/env bash
# Builds and tests the ROS 2 packages of this repository.
# Usage: tools/test-ros.sh [package ...]    (no package = all)
set -eo pipefail
cd "$(dirname "$0")/.."
source /opt/ros/jazzy/setup.bash
set -u
out="${HIVE_BUILD:-$HOME/.cache/hive-build}"
pick=(); [ $# -gt 0 ] && pick=(--packages-up-to "$@")
colcon --log-base "$out/log" build --base-paths contracts/ros robots firmware desktop sim --build-base "$out/build" --install-base "$out/install" "${pick[@]}"
set +u; source "$out/install/setup.bash"; set -u
colcon --log-base "$out/log" test --base-paths contracts/ros robots firmware desktop sim --build-base "$out/build" --install-base "$out/install" "${pick[@]}"
colcon --log-base "$out/log" test-result --test-result-base "$out/build" --verbose

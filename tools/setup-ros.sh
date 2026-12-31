#!/usr/bin/env bash
# Installs ROS 2 Jazzy, Gazebo and the packages that Hive uses, on Ubuntu 24.04 (a computer, a virtual machine or WSL 2).
# Usage: tools/setup-ros.sh
# It may be run again at any time. Steps for the repository follow the official guide:
# https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html (read 25 December 2026)
set -euo pipefail

. /etc/os-release
if [ "${VERSION_CODENAME:-}" != noble ]; then
  echo "This script needs Ubuntu 24.04. This is ${PRETTY_NAME:-another system}." >&2
  exit 1
fi

sudo apt-get update
sudo apt-get install -y software-properties-common curl git
sudo add-apt-repository -y universe

if ! dpkg -s ros2-apt-source >/dev/null 2>&1; then
  latest=$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/ros-infrastructure/ros-apt-source/releases/latest)
  version=${latest##*/}
  deb=$(mktemp --suffix=.deb)
  curl -fsSL -o "$deb" "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${version}/ros2-apt-source_${version}.noble_all.deb"
  sudo dpkg -i "$deb"
  rm -f "$deb"
fi

sudo apt-get update
sudo apt-get upgrade -y
sudo apt-get install -y \
  ros-jazzy-desktop ros-dev-tools \
  ros-jazzy-ros-gz ros-jazzy-gz-ros2-control \
  ros-jazzy-ros2-control ros-jazzy-ros2-controllers \
  ros-jazzy-navigation2 ros-jazzy-nav2-bringup ros-jazzy-slam-toolbox \
  ros-jazzy-robot-localization ros-jazzy-moveit \
  ros-jazzy-twist-mux ros-jazzy-domain-bridge \
  ros-jazzy-usb-cam ros-jazzy-xacro ros-jazzy-joint-state-publisher-gui \
  ros-jazzy-rosbag2-storage-mcap \
  ros-jazzy-laser-filters ros-jazzy-pcl-ros ros-jazzy-depth-image-proc liburdfdom-tools

line='source /opt/ros/jazzy/setup.bash'
grep -qxF "$line" ~/.bashrc 2>/dev/null || echo "$line" >> ~/.bashrc

echo
echo "Done. Open a new terminal and try:  ros2 doctor"

"""Made up by hand. It opens a network connection to the computer it runs on, and says so in its error when it can not."""
import os
import socket
from pathlib import Path

from launch import LaunchDescription


def generate_launch_description():
    errors = []
    port = int(Path(__file__).with_name("port.txt").read_text())  # the test listens there
    for host in os.environ.get("HOSTS", "127.0.0.1,10.0.2.2,169.254.1.2,1.1.1.1").split(","):
        try:
            socket.create_connection((host, 80 if host == "1.1.1.1" else port), timeout=2).close()
            return LaunchDescription([])
        except OSError as wrong:
            errors.append(f"{host} {wrong.strerror or wrong}")
    cards = [line.split(":")[0].strip() for line in open("/proc/net/dev") if ":" in line]
    raise RuntimeError(f"no network, cards: {cards}, " + ", ".join(errors))

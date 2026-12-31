"""Made up by hand. It starts processes until it is not allowed to any more. 2000 is its own end, for a broken wall."""
import os
import time

from launch import LaunchDescription


def generate_launch_description():
    for number in range(2000):
        try:
            child = os.fork()
        except OSError as wrong:
            raise RuntimeError(f"stopped after {number}: {wrong.strerror}") from None
        if child == 0:
            time.sleep(60)
            os._exit(0)
    return LaunchDescription([])

"""Made up by hand. It never ends, and leaves a second process behind that does not end either."""
import os
import time


def generate_launch_description():
    if os.fork() == 0:
        os.setsid()
    while True:
        time.sleep(1)

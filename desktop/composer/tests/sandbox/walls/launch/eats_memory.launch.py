"""Made up by hand. It takes memory until it is stopped. 8 GB is its own end, for a broken wall."""
from launch import LaunchDescription


def generate_launch_description():
    held = [bytearray(50 * 2**20) for _ in range(160)]
    return LaunchDescription([]) if held else None

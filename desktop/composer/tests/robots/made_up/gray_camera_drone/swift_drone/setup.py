from setuptools import find_packages, setup

setup(
    name="swift_drone",
    version="0.2.0",
    packages=find_packages(),
    entry_points={"console_scripts": [
        "offboard = swift_drone.offboard:main",
        "down_camera = swift_drone.down_camera:main",
    ]},
)

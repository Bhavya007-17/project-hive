from glob import glob

from setuptools import find_packages, setup

name = "hive_sim_drone"

setup(
    name=name,
    version="0.1.0",
    packages=find_packages(include=[name]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{name}"]),
        (f"share/{name}", ["package.xml"]),
        (f"share/{name}/launch", glob("launch/*.py")),
        (f"share/{name}/config", glob("config/*.yaml")),
    ],
    install_requires=["setuptools"],
    extras_require={"test": ["pytest"]},
    zip_safe=True,
    maintainer="CRO Labs",
    maintainer_email="noreply@github.com",
    description="The drone in Gazebo Harmonic with the real PX4 code",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "gimbal = hive_sim_drone.gimbal:main",
            "hover_flight = hive_sim_drone.hover_flight:main",
            "pilot_radio = hive_sim_drone.pilot_radio:main",
        ]
    },
)

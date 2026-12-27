from glob import glob

from setuptools import find_packages, setup

name = "hive_sim_rover"

setup(
    name=name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{name}"]),
        (f"share/{name}", ["package.xml"]),
        (f"share/{name}/launch", glob("launch/*.py")),
    ],
    install_requires=["setuptools"],
    extras_require={"test": ["pytest"]},
    zip_safe=True,
    maintainer="CRO Labs",
    maintainer_email="noreply@github.com",
    description="Practice for the rover in Gazebo",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "fetch_box = hive_sim_rover.fetch_box:main",
            "grip_helper = hive_sim_rover.grip_helper:main",
            "load_box = hive_sim_rover.load_box:main",
            "pick_box = hive_sim_rover.pick_box:main",
        ]
    },
)

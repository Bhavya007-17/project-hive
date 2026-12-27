from setuptools import find_packages, setup

name = "hive_sim_arena"

setup(
    name=name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{name}"]),
        (f"share/{name}", ["package.xml"]),
        (f"share/{name}/launch", ["launch/room.launch.py"]),
    ],
    install_requires=["setuptools"],
    extras_require={"test": ["pytest"]},
    zip_safe=True,
    maintainer="CRO Labs",
    maintainer_email="noreply@github.com",
    description="The demo room of Project Hive in Gazebo Harmonic",
    license="Apache-2.0",
    entry_points={
        "console_scripts": [
            "make_room = hive_sim_arena.make_room:main",
            "mule_to_rover = hive_sim_arena.trips:main_to_rover",
            "mule_home = hive_sim_arena.trips:main_home",
        ]
    },
)

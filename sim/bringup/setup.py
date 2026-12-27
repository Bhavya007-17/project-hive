from setuptools import find_packages, setup

name = "hive_sim_bringup"

setup(
    name=name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{name}"]),
        (f"share/{name}", ["package.xml"]),
        (f"share/{name}/launch", ["launch/everything.launch.py"]),
    ],
    install_requires=["setuptools"],
    extras_require={"test": ["pytest"]},
    zip_safe=True,
    maintainer="CRO Labs",
    maintainer_email="noreply@github.com",
    description="The launch file for everything and the scorer of the simulation",
    license="Apache-2.0",
    entry_points={"console_scripts": ["scripted_run = hive_sim_bringup.scripted_run:main"]},
)

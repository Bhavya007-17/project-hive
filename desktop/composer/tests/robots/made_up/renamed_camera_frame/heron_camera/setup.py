from setuptools import find_packages, setup

setup(
    name="heron_camera",
    version="1.2.0",
    packages=find_packages(),
    entry_points={"console_scripts": ["camera_node = heron_camera.camera_node:main"]},
)

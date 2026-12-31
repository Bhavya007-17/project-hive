"""Builds the image of the sandbox: python -m hive_composer.sandbox.build. It needs the network, and no robot code is near."""

import subprocess
import sys

from hive_composer.sandbox.box import HERE, IMAGE, image_recipe


def main() -> int:
    command = ["podman", "build", "--pull=missing", f"--label=hive.recipe={image_recipe()}", f"--tag={IMAGE}", str(HERE / "image")]
    return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())

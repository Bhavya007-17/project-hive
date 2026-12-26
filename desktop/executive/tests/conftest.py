import os

import pytest

from hive_exec.testing import build

NEEDS = {"network": "needs a network", "key": "needs a key", "ros": "needs ROS 2"}


def pytest_configure(config):
    for name, why in NEEDS.items():
        config.addinivalue_line("markers", f"{name}: {why}; skipped unless HIVE_RUN_MARKED=1")


def pytest_collection_modifyitems(config, items):
    if os.environ.get("HIVE_RUN_MARKED") == "1":
        return
    for item in items:
        for name, why in NEEDS.items():
            if name in item.keywords:
                item.add_marker(pytest.mark.skip(reason=f"{why}; set HIVE_RUN_MARKED=1 to run it"))


@pytest.fixture
def ctx():
    return build.make_ctx()

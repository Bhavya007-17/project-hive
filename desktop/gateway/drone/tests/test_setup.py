"""Shows that the folder is set up. Put your own tests beside this file."""

import fastapi
import mavsdk
import uvicorn

import hive_drone_gateway
from hive_common import pages


def test_everything_can_be_imported():
    assert hive_drone_gateway.__doc__ and fastapi and uvicorn and mavsdk
    assert (pages.FOLDER / "gateway/gateway_state.schema.json").is_file()

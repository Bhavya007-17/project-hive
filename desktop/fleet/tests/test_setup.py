"""Shows that the folder is set up. Put your own tests beside this file."""

import fastapi
import httpx
import uvicorn

import hive_fleet
from hive_common import pages


def test_everything_can_be_imported():
    assert hive_fleet.__doc__ and fastapi and httpx and uvicorn
    assert (pages.FOLDER / "gateway/fleet_status.schema.json").is_file()

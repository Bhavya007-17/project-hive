import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from ament_index_python.packages import get_package_share_directory

from hive_sim_drone import px4
from hive_sim_drone.drone import DOWN_CAMERA_BELOW_BASE_M, HEIGHT_ON_GROUND_M
from hive_sim_drone.search_points import VIEW_ACROSS_RAD, search_points

CONFIG = Path(__file__).parents[1] / "config"
FILES = [CONFIG / "px4_simulation.yaml", CONFIG / "px4_flight.yaml"]


@pytest.fixture(scope="module")
def model():
    file = Path(get_package_share_directory("drone_description")) / "urdf" / "drone.urdf.xacro"
    return ET.fromstring(
        subprocess.run(["xacro", str(file), "sim:=true"], check=True, capture_output=True, text=True).stdout
    )


def origin(model, joint):
    return [
        float(part)
        for part in next(j for j in model.iter("joint") if j.get("name") == joint).find("origin").get("xyz").split()
    ]


def test_px4_knows_the_motor_places_of_the_model(model):
    settings = px4.read_settings(FILES)
    for i in range(4):
        x, y, _ = origin(model, f"rotor_{i}_joint")
        assert (settings[f"CA_ROTOR{i}_PX"], settings[f"CA_ROTOR{i}_PY"]) == pytest.approx((x, -y))


def test_flight_numbers_agree_with_the_model(model):
    feet = [c for c in model.iter("collision") if c.get("name").startswith("foot")]
    lowest = min(
        float(c.find("origin").get("xyz").split()[2]) - float(c.find("geometry/sphere").get("radius")) for c in feet
    )
    assert -lowest == pytest.approx(HEIGHT_ON_GROUND_M)
    camera = sum(origin(model, joint)[2] for joint in ("gimbal_roll_joint", "gimbal_pitch_joint", "down_camera_joint"))
    assert -camera == pytest.approx(DOWN_CAMERA_BELOW_BASE_M)
    down = next(sensor for sensor in model.iter("sensor") if sensor.get("name") == "down")
    assert float(down.findtext("camera/horizontal_fov")) == pytest.approx(VIEW_ACROSS_RAD)


def test_settings_that_make_the_drone_fly_without_gps():
    settings = px4.read_settings(FILES)
    wanted = {
        "EKF2_EV_CTRL": 11,
        "EKF2_HGT_REF": 3,
        "EKF2_OF_CTRL": 0,
        "SYS_HAS_MAG": 0,
        "SYS_HAS_GPS": 0,
        "COM_HOME_EN": 0,
    }
    assert {name: settings[name] for name in wanted} == wanted


def test_px4_joins_the_drone_that_is_already_there():
    given = px4.environment("hive_arena", "drone_01", {"MPC_THR_HOVER": 0.47})
    assert given["PX4_GZ_STANDALONE"] == "1" and given["PX4_GZ_MODEL_NAME"] == "drone_01"
    assert given["PX4_PARAM_MPC_THR_HOVER"] == "0.47"
    assert "PX4_SIM_MODEL" not in given


def write(folder, name, text):
    file = folder / name
    file.write_text(text, encoding="utf-8")
    return file


def test_a_setting_may_stand_in_one_file_only(tmp_path):
    files = [write(tmp_path, "a.yaml", "MPC_THR_HOVER: 0.47\n"), write(tmp_path, "b.yaml", "MPC_THR_HOVER: 0.5\n")]
    with pytest.raises(ValueError, match="MPC_THR_HOVER is already set"):
        px4.read_settings(files)


@pytest.mark.parametrize("value", ["yes", "fast", "[1]"])
def test_a_setting_must_be_a_number(tmp_path, value):
    with pytest.raises(ValueError, match="needs a number"):
        px4.read_settings([write(tmp_path, "a.yaml", f"SYS_HAS_GPS: {value}\n")])


def built_px4(folder, tag):
    build = folder / px4.BUILD
    (build / "bin").mkdir(parents=True)
    (build / "bin" / "px4").touch()
    version = build / "src" / "lib" / "version"
    version.mkdir(parents=True)
    (version / "build_git_version.h").write_text(f'#define PX4_GIT_TAG_STR "{tag}"\n', encoding="utf-8")
    return build


def test_px4_must_be_there_and_have_the_right_version(tmp_path):
    with pytest.raises(FileNotFoundError, match="no built PX4"):
        px4.build_folder(tmp_path)
    build = built_px4(tmp_path / "good", "v1.18.0")
    assert px4.build_folder(tmp_path / "good") == build
    built_px4(tmp_path / "old", "v1.17.0")
    with pytest.raises(RuntimeError, match=r"is v1\.17\.0, but we fly v1\.18\.0"):
        px4.build_folder(tmp_path / "old")


def test_search_pattern_stays_in_the_room():
    points = search_points()
    assert len(points) == 4
    assert all(2.6 <= x <= 4.8 and math.fabs(y) < 1.9 for x, y in points)

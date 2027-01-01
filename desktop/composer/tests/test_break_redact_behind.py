"""A password without quotes that has more behind it on its line, as in shell lines. Every password is made up."""

import pytest

from .test_break_redact import everything, pytestmark, run  # noqa: F401

LINES = {"shell.sh": "export MQTT_PASSWORD={} && ros2 run bridge bridge\n", "start.sh": "MQTT_PASSWORD={} ros2 launch bridge bridge.launch.py\n",
         "docker.sh": "docker run -e MQTT_PASSWORD={} bridge:latest\n", "Dockerfile": "ENV MQTT_PASSWORD={} ROS_DOMAIN_ID=7\n",
         "launch.sh": "ros2 launch bridge bridge.launch.py mqtt_password:={} port:=1883\n", "login.txt": "user=pilot password={} host=lab\n"}


@pytest.mark.parametrize("name", LINES)
@pytest.mark.parametrize("password", ["Gr8MuleKx27vQ", "Gr8&MuleKx27vQ", "Gr8Mule.Kx27vQ"])
def test_a_password_with_more_behind_it_stays_in_no_other_file(tmp_path, name, password):
    _, cleaned, place = run(tmp_path, ("deploy_config", name, LINES[name].format(password).encode()),
                            ("deploy_config", "a.py", f"send('{password}')\n".encode()),
                            ("deploy_config", "a.xml", f"<note>type {password.replace('&', '&amp;')} first</note>\n".encode()))
    assert "Kx27vQ" not in everything(cleaned, place)


def test_the_words_behind_it_stay_in_the_other_files(tmp_path):
    text = "ros2 launch bridge_2 bridge_2.launch.py robot:=robot-117a\n"
    _, _, place = run(tmp_path, ("deploy_config", "start.sh", f"MQTT_PASSWORD=Gr8MuleKx27vQ {text}".encode()), ("deploy_config", "other.sh", text.encode()))
    assert next(place.rglob("other.sh")).read_text() == text

"""The ROS environment that compose files, Dockerfiles, systemd units, .env files and start scripts set."""

import pytest

from hive_composer.read import check_quotes, facts, parse
from hive_composer.read.intake import Intake, Taken


def read(folder, files):
    for name, content in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(content, encoding="utf-8")
    taken = Intake("rover-01", (Taken("code1", "code", ".", "sha256:" + "0" * 64),), (), (), ())
    return check_quotes.verify(facts.build(parse.read_folder(folder), taken, "Rover"), {"code1": folder})


def said(built):
    return [(one["name"], one["value"], one["sources"][0]["lines"][0]) for one in built["facts"]]


def not_read(built):
    return [one["text"] for one in built["gaps"] if ".not_read_" in one["id"]]


@pytest.mark.parametrize("name, content, expected", [
    ("docker-compose.yml", "services:\n  robot:\n    environment:\n      - ROS_DOMAIN_ID=42\n      - 'RMW_IMPLEMENTATION=rmw_cyclonedds_cpp'\n"
     "      - ROS_STATIC_PEERS=10.0.0.5;10.0.0.6\n",
     [("ROS_DOMAIN_ID", 42, 4), ("RMW_IMPLEMENTATION", "rmw_cyclonedds_cpp", 5), ("ROS_STATIC_PEERS", "10.0.0.5;10.0.0.6", 6)]),
    ("docker/compose.robot.yaml", "x-all: &all\n  environment:\n    ROS_DOMAIN_ID: \"42\"\n    ROS_SECURITY_ENABLE: 'true'\n",
     [("ROS_DOMAIN_ID", 42, 3), ("ROS_SECURITY_ENABLE", "true", 4)]),
    ("compose.yaml", "services: {robot: {environment: {ROS_DOMAIN_ID: 42, RMW_IMPLEMENTATION: rmw_zenoh_cpp}}}\n",
     [("ROS_DOMAIN_ID", 42, 1), ("RMW_IMPLEMENTATION", "rmw_zenoh_cpp", 1)]),
    ("Dockerfile", "FROM ros:jazzy\nENV ROS_DOMAIN_ID 42\nENV RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \\\n    ROS_SECURITY_STRATEGY=Enforce\n",
     [("ROS_DOMAIN_ID", 42, 2), ("RMW_IMPLEMENTATION", "rmw_cyclonedds_cpp", 3), ("ROS_SECURITY_STRATEGY", "Enforce", 4)]),
    ("robot.service", "[Service]\nEnvironment=\"ROS_DOMAIN_ID=7\" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST\nExecStart=/opt/start\n",
     [("ROS_DOMAIN_ID", 7, 2), ("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST", 2)]),
    (".env", "ROS_DOMAIN_ID=5\n", [("ROS_DOMAIN_ID", 5, 1)]),
    ("start.sh", "source /opt/ros/jazzy/setup.bash && export ROS_DOMAIN_ID=5; RMW_IMPLEMENTATION=rmw_fastrtps_cpp ros2 launch a b.py\n",
     [("ROS_DOMAIN_ID", 5, 1), ("RMW_IMPLEMENTATION", "rmw_fastrtps_cpp", 1)]),
    ("start", "#!/bin/bash\nif [ -z \"$DISPLAY\" ]; then\n  echo none\nfi\ndocker run -e ROS_DOMAIN_ID=5 robot\n", [("ROS_DOMAIN_ID", 5, 5)]),
    ("start.bash", "export ROS_DOMAIN_ID=5\n", [("ROS_DOMAIN_ID", 5, 1)]),
    ("start.sh", "cd /opt && . ./setup.sh && \\\n  export ROS_DOMAIN_ID=5\n", [("ROS_DOMAIN_ID", 5, 2)]),
    ("start.sh", "unset ROS_DOMAIN_ID\n[ -f x ] || exit 0\nexport ROS_DOMAIN_ID=232\n", [("ROS_DOMAIN_ID", 232, 3)]),
    ("start.sh", "function log {\n  echo \"$1\"\n}\necho 'if a; then'\nexport ROS_DOMAIN_ID=0\n", [("ROS_DOMAIN_ID", 0, 5)]),
    ("start.sh", "docker run --rm \\\n  -e ROS_DOMAIN_ID=5 \\\n  robot bash -c \"source /opt/setup.bash && ros2 launch a b.py\"\n",
     [("ROS_DOMAIN_ID", 5, 2)]),
    ("Dockerfile", "FROM ros:jazzy AS base\nENV ROS_DOMAIN_ID=42\nFROM base AS build\nRUN colcon build\nFROM Base\nCMD [\"ros2\"]\n",
     [("ROS_DOMAIN_ID", 42, 2)]),
    ("compose.yaml", "x-env: &env\n  ROS_DOMAIN_ID: 42\nservices:\n  sim:\n    profiles: [sim]\n    environment: *env\n"
     "  robot:\n    build: {args: {A: 1}}\n    environment:\n      <<: *env\n      B: 1\n", [("ROS_DOMAIN_ID", 42, 2)]),
    ("compose.yaml", "services:\n  robot:\n    command: >\n      bash -c \"source /opt/ros/jazzy/setup.bash &&\n      ROS_DOMAIN_ID=42 ros2 launch a b.py\"\n",
     [("ROS_DOMAIN_ID", 42, 5)]),
])
def test_what_a_deployment_file_sets_is_a_fact_with_its_line(tmp_path, name, content, expected):
    built = read(tmp_path, {name: content})
    assert said(built) == expected and not built["unclear"] and not not_read(built)
    assert {one["sources"][0]["kind"] for one in built["facts"]} == {"deploy_config"}
    kinds = {"RMW_IMPLEMENTATION": "middleware", "ROS_SECURITY_ENABLE": "security_mode", "ROS_SECURITY_STRATEGY": "security_mode"}
    assert all(one["kind"] == kinds.get(one["name"], "parameter") for one in built["facts"])


@pytest.mark.parametrize("name, content", [
    ("compose.yaml", "services:\n  a:\n    environment:\n      - ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-0}\n"),
    ("compose.yaml", "services:\n  a:\n    environment:\n      - ROS_DOMAIN_ID\n"),
    ("compose.yaml", "services:\n  a:\n    environment:\n      ROS_DOMAIN_ID:\n"),
    ("Dockerfile", "FROM ros:jazzy\nRUN echo 'export ROS_DOMAIN_ID=42' >> /root/.bashrc\n"),
    ("start.sh", "if [ \"$1\" = lab ]; then\n  export ROS_DOMAIN_ID=42\nfi\n"),
    ("start.sh", "if [ \"$1\" = lab ]; then export ROS_DOMAIN_ID=42; fi\n"),
    ("start.sh", "[ -z \"$ROS_DOMAIN_ID\" ] && export ROS_DOMAIN_ID=42\n"),
    ("start.sh", ": \"${ROS_DOMAIN_ID:=42}\"\n"),
    ("start.sh", "log 'starts with ROS_DOMAIN_ID=42'\n"),
    ("start.sh", "lab() {\n  export ROS_DOMAIN_ID=42\n}\n"),
    ("start.sh", "cat > /etc/robot.env <<EOF\nROS_DOMAIN_ID=42\nEOF\n"),
    ("start.sh", "export ROS_DOMAIN_ID=$(hostname | tr -dc 0-9)\n"),
    ("robot.service", "[Service]\nEnvironment=ROS_DOMAIN_ID=%i\n"),
    ("start.sh", "$SIM && export ROS_DOMAIN_ID=42\n"),
    ("start.sh", "(( sim )) && export ROS_DOMAIN_ID=42\n"),
    ("start.sh", "grep -q sim /etc/robot && export ROS_DOMAIN_ID=42\n"),
    ("start.sh", "cd /opt && grep -q sim robot && export ROS_DOMAIN_ID=42\n"),
    ("start.sh", "bash -c \"ping -c1 host && export ROS_DOMAIN_ID=42\"\n"),
    ("start.sh", "[ \"$1\" = lab ] && \\\n  export ROS_DOMAIN_ID=42\n"),
    ("start.sh", "[ \"$1\" = lab ] &&\n  export ROS_DOMAIN_ID=42\n"),
    ("start.sh", "sim_wanted &&\n  # the lab\n  export ROS_DOMAIN_ID=42\n"),
    ("start.sh", "[[ $1 == lab ]] && {\n  export ROS_DOMAIN_ID=42\n}\n"),
    ("start.sh", "function sim {\n  export ROS_DOMAIN_ID=42\n}\n"),
    ("start.sh", "if a; then\n  echo 'x; done'\n  export ROS_DOMAIN_ID=42\nfi\n"),
    ("start.sh", "ros2 launch a b.py\nexit 0\nexport ROS_DOMAIN_ID=42\n"),
    ("start.sh", "export ROS_DOMAIN_ID=42\nunset ROS_DOMAIN_ID\nros2 launch a b.py\n"),
    ("start.sh", "export ROS_DOMAIN_ID=42\nif sim; then\n  unset -v RMW_IMPLEMENTATION ROS_DOMAIN_ID\nfi\n"),
    ("start.sh", "export ROS_DOMAIN_ID=999\n"),
    ("start.sh", "export ROS_DOMAIN_ID=233\n"),
    ("start.sh", "export ROS_DOMAIN_ID=042\n"),  # ROS 2 reads it as an octal number: 34
    ("Dockerfile", "FROM ros:jazzy AS test\nENV ROS_DOMAIN_ID=42\nRUN colcon test\n\nFROM ros:jazzy\nCMD [\"ros2\"]\n"),
    ("compose.yaml", "services:\n  robot:\n    build:\n      context: .\n      args:\n        ROS_DOMAIN_ID: 42\n"),
    ("compose.yaml", "services:\n  robot:\n    build:\n      args: [ROS_DOMAIN_ID=42]\n"),
    ("compose.yaml", "services:\n  robot:\n    labels:\n      ROS_DOMAIN_ID: 42\n"),
    ("compose.yaml", "services:\n  sim:\n    profiles: [sim]\n    environment:\n      - ROS_DOMAIN_ID=42\n"),
    ("compose.yaml", "services: {sim: {environment: {ROS_DOMAIN_ID: 42}, profiles: [sim]}}\n"),
    ("compose.yaml", "services:\n  sim:\n  environment:\n      - ROS_DOMAIN_ID=42\n - broken\n"),
    (".env.example", "ROS_DOMAIN_ID=42\n"),
    ("docker-compose.example.yml", "services:\n  a:\n    environment:\n      - ROS_DOMAIN_ID=42\n"),
])
def test_a_value_that_the_file_does_not_settle_is_asked_and_no_fact(tmp_path, name, content):
    built = read(tmp_path, {name: content})
    assert not built["facts"] and [one["name"] for one in built["unclear"]] == ["ROS_DOMAIN_ID"] and not not_read(built)


@pytest.mark.parametrize("name, content", [
    ("compose.yaml", "services:\n  a:\n    environment:\n      # - ROS_DOMAIN_ID=42\n      - MY_ROS_DOMAIN_ID=42\n"),
    ("Dockerfile", "FROM ros:jazzy\n# ENV ROS_DOMAIN_ID=42\nARG ROS_DOMAIN_ID=42\n"),
    ("robot.service", "[Service]\n;Environment=ROS_DOMAIN_ID=42\n#Environment=ROS_DOMAIN_ID=42\n"),
    (".env", "ROS_DOMAIN_ID=\n"),
    ("start.sh", "echo \"Usage: export A=1; export ROS_DOMAIN_ID=42; ros2 launch\"\ngrep -q 'ROS_DOMAIN_ID=42' ~/.bashrc\n"),
    ("start.sh", "echo \"Runs with ROS_DOMAIN_ID=42\"\nif [ \"$ROS_DOMAIN_ID\" = \"42\" ]; then echo lab; fi\n"),
    ("settings.json", "{\"speed\": 1}\n"),
])
def test_a_deployment_file_in_which_nothing_was_found_counts_as_not_read(tmp_path, name, content):
    built = read(tmp_path, {name: content})
    assert not built["facts"] and not built["unclear"]
    (text,) = not_read(built)
    assert name in text and "deployment" in text


LAUNCH = """from launch import LaunchDescription
from launch.actions import *


def generate_launch_description():
    return LaunchDescription([
        %s,
    ])
"""


@pytest.mark.parametrize("name, content, expected", [
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable('ROS_DOMAIN_ID', '42')", [("ROS_DOMAIN_ID", 42, 7)]),
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable(\n            name='ROS_SECURITY_ENABLE', value='true')", [("ROS_SECURITY_ENABLE", "true", 7)]),
    ("launch/a.launch.py", LAUNCH % "GroupAction([SetEnvironmentVariable('ROS_AUTOMATIC_DISCOVERY_RANGE', 'LOCALHOST')])",
     [("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST", 7)]),
    ("launch/a.launch.xml", "<launch>\n  <set_env name=\"ROS_DOMAIN_ID\" value=\"42\"/>\n</launch>\n", [("ROS_DOMAIN_ID", 42, 2)]),
    ("launch/a.launch.yaml", "launch:\n- set_env:\n    name: ROS_SECURITY_ENABLE\n    value: true\n", [("ROS_SECURITY_ENABLE", "true", 2)]),
])
def test_what_a_launch_file_sets_is_the_same_fact_as_that_of_a_script(tmp_path, name, content, expected):
    built = read(tmp_path, {name: content})
    assert said(built) == expected and not built["unclear"]


@pytest.mark.parametrize("name, content", [
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable('ROS_DOMAIN_ID', LaunchConfiguration('domain'))"),
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable('ROS_DOMAIN_ID', '999')"),
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable('ROS_DOMAIN_ID', '42', condition=IfCondition(sim))"),
    ("launch/a.launch.py", LAUNCH % "GroupAction([SetEnvironmentVariable('ROS_DOMAIN_ID', '42')], condition=IfCondition(sim))"),
    ("launch/a.launch.py", LAUNCH % "*([SetEnvironmentVariable('ROS_DOMAIN_ID', '42')] if sim else [])"),
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable('ROS_DOMAIN_ID', '42'),\n        UnsetEnvironmentVariable('ROS_DOMAIN_ID')"),
    ("launch/a.launch.xml", "<launch>\n  <set_env name=\"ROS_DOMAIN_ID\" value=\"$(env D 0)\"/>\n</launch>\n"),
    ("launch/a.launch.xml", "<launch>\n  <group if=\"$(var sim)\">\n    <set_env name=\"ROS_DOMAIN_ID\" value=\"42\"/>\n  </group>\n</launch>\n"),
    ("launch/a.launch.xml", "<launch>\n  <set_env name=\"ROS_DOMAIN_ID\" value=\"42\"/>\n  <unset_env name=\"ROS_DOMAIN_ID\"/>\n</launch>\n"),
    ("launch/a.launch.yaml", "launch:\n- group:\n    if: $(var sim)\n    children:\n    - set_env: {name: ROS_DOMAIN_ID, value: '42'}\n"),
])
def test_what_something_decides_in_a_launch_file_is_asked(tmp_path, name, content):
    built = read(tmp_path, {name: content})
    assert not built["facts"] and [one["name"] for one in built["unclear"]] == ["ROS_DOMAIN_ID"]


@pytest.mark.parametrize("name, content", [
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable('RCUTILS_COLORIZED_OUTPUT', '1')"),
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable('ROS_DOMAIN_ID', '')"),
    ("launch/a.launch.py", LAUNCH % "SetEnvironmentVariable(['A', 'B'], '42'), SetEnvironmentVariable()"),
    ("launch/a.launch.py", LAUNCH % "SetLaunchConfiguration('ROS_DOMAIN_ID', '42')"),
    ("launch/a.launch.xml", "<launch>\n  <!-- <set_env name=\"ROS_DOMAIN_ID\" value=\"42\"/> -->\n  <set_env name=\"A\" value=\"42\"/>\n</launch>\n"),
])
def test_another_variable_of_a_launch_file_says_nothing(tmp_path, name, content):
    built = read(tmp_path, {name: content})
    assert not built["facts"] and not built["unclear"]

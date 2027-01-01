"""A video that runs beside ROS 2 makes no stream card, so each place where one starts is named."""

import pytest

from hive_composer.read import parse

PIPELINE = "gst-launch-1.0 v4l2src ! x264enc ! rtph264pay ! udpsink host=192.0.2.10 port=5600"


def gaps(folder, name, text):
    """The places that are named, and the gaps that count files as not read."""
    (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text, "utf-8")
    found = parse.read_folder(folder).gaps
    return [one for one in found if one["id"].startswith("video")], [one["id"] for one in found if "not_read" in one["id"]]


@pytest.mark.parametrize(("name", "text", "says", "lines"), [
    ("scripts/video.sh", f"#!/bin/bash\n{PIPELINE}\n", "GStreamer", [[2, 2]]),
    ("video.service", f"[Service]\nExecStart=/usr/bin/{PIPELINE}\n", "GStreamer", [[2, 2]]),
    ("docker-compose.yml", f"services:\n  video:\n    command: {PIPELINE}\n", "GStreamer", [[3, 3]]),
    ("Dockerfile", f"FROM x\nRUN apt-get install gstreamer1.0-tools\nCMD {PIPELINE}\n", "GStreamer", [[3, 3]]),
    ("a.py", 'import cv2\ncap = cv2.VideoCapture("rtsp://192.0.2.5:8554/front", cv2.CAP_GSTREAMER)\n', "GStreamer and RTSP",
     [[2, 2]]),
    ("a.py", 'left = open_("rtsp://192.0.2.5/left")\nright = open_("rtsps://192.0.2.5/right")\n', "RTSP", [[1, 1], [2, 2]]),
    ("a.py", "pipe = Gst.parse_launch(\n    text)\n", "GStreamer", [[1, 1]]),
    ("a.py", "from aiortc import RTCPeerConnection\npeer = RTCPeerConnection()\n", "WebRTC", [[2, 2]]),
    ("a.cpp", "void f() {\n  pipe_ = gst_parse_launch(text, &error);\n}\n", "GStreamer", [[2, 2]]),
    ("a.cpp", 'void f() {\n  cap_.open("rtsp://192.0.2.5/front");  // the front camera\n}\n', "RTSP", [[2, 2]]),
    ("a.cpp", "void f() {\n  peer_ = std::make_shared<rtc::PeerConnection>(config);\n}\n", "WebRTC", [[2, 2]]),
    ("launch/a.launch.py", 'def generate_launch_description():\n    return [ExecuteProcess(cmd=["gst-launch-1.0", "x"])]\n',
     "GStreamer", [[2, 2]]),
    ("launch/a.launch.xml", '<launch>\n  <executable cmd="gst-launch-1.0 x"/>\n</launch>\n', "GStreamer", [[2, 2]]),
    ("config/camera.yaml", 'camera:\n  ros__parameters:\n    # rtsp://192.0.2.9/old\n    url: "rtsp://192.0.2.5/front"\n', "RTSP", [[4, 4]]),
    ("config/camera.yaml", 'camera:\n  ros__parameters:\n    rtsp_url: "<hidden>"\n', "RTSP", [[3, 3]]),
    ("config/cameras.yaml", "front:\n  rtsp_url: 192.0.2.5/front\n", "RTSP", [[2, 2]]),
    ("a.py", "url = 'RTSP://192.0.2.5/front'\n", "RTSP", [[1, 1]]),
    ("a.py", "url = 'rtsp://' + self.host\n", "RTSP", [[1, 1]]),
    ("a.py", "url = f'rtsp://{self.host}/front'\n", "RTSP", [[1, 1]]),
    ("a.cpp", 'auto url = std::string("rtsp://") + host;\n', "RTSP", [[1, 1]]),
    ("a.cpp", 'void f() {\n  snprintf(url, 80, "rtsp://%s/front", host);\n}\n', "RTSP", [[2, 2]]),
    ("start.sh", "ffmpeg -f v4l2 -i /dev/video0 -f mpegts udp://192.0.2.10:5000\n", "FFmpeg", [[1, 1]]),
    ("start.sh", "ffmpeg \\\n  -f v4l2 -i /dev/video0 \\\n  -f mpegts udp://192.0.2.10:5000\n", "FFmpeg", [[1, 1]]),
    ("a.py", "run([\n    'ffmpeg', '-i', '/dev/video0',\n    '-f', 'rtp', f'rtp://{host}:5000'])\n", "FFmpeg", [[2, 2]]),
])
def test_each_place_that_starts_a_video_without_ros_is_one_gap_that_blocks_nothing(tmp_path, name, text, says, lines):
    named, not_read = gaps(tmp_path, name, text)
    assert [one["source"]["lines"] for one in named] == lines and not not_read
    for one in named:
        assert (one["kind"], one["blocks"], one["closed_by"]) == ("unreadable_source", "nothing", "person")
        assert f"({says})" in one["text"] and "192.0.2" not in one["text"]


@pytest.mark.parametrize(("name", "text"), [
    ("scripts/video.sh", f"#!/bin/bash\n# {PIPELINE}\nls  # rtsp://192.0.2.5/front\n"),
    ("scripts/video.sh", '#!/bin/bash\necho "Open rtsp://192.0.2.5/front in a player"\n'),
    ("a.py", '"""Shows rtsp://192.0.2.5/front with gst-launch-1.0."""\n# Gst.parse_launch(text)\nx = 1\n'),
    ("a.py", "from aiortc import RTCPeerConnection\nargs = parse_launch_args(x)\n"),
    ("a.cpp", '/* gst_parse_launch(text)\n   rtsp://192.0.2.5/front */\n#if 0\nauto p = gst_parse_launch(t, 0);\n#endif\n'),
    ("launch/a.launch.xml", '<launch>\n  <!-- <executable\n  cmd="gst-launch-1.0 x"/> -->\n</launch>\n'),
    ("a.py", "raise ValueError('The address must start with rtsp://')\n"),
    ("a.py", "raise ValueError('Give an address such as rtsp://192.0.2.5/front')\n"),
    ("a.py", "self.get_logger().error(f'No picture from rtsp://{host}')\n"),
    ("a.py", "if not url.startswith(('rtsp://', 'http://')):\n    pass\n"),
    ("a.cpp", 'void f() {\n  RCLCPP_ERROR(get_logger(), "No picture from rtsp://%s", host);\n}\n'),
    ("config/camera.yaml", 'camera:\n  ros__parameters:\n    rtsp_url: ""\n    other: 1\n'),
    ("a.py", "parser.add_argument('--url', help='for example rtsp://192.0.2.5/front')\n"),
    ("a.py", "run(['ffmpeg', '-i', 'a.avi', 'a.mp4'])\nlink = 'udp://192.0.2.10:14550'\n"),
    ("config/camera.yaml", "camera:\n  ros__parameters:\n    rtsp_port: 8554\n"),
    ("setup.sh", "apt-get install -y ffmpeg\nffmpeg -i a.avi a.mp4\n"),
    ("Dockerfile", "FROM x\nRUN apt-get install -y ffmpeg \\\n  curl\nENV ROUTE=udp://192.0.2.10:14550\n"),
])
def test_a_comment_a_printed_line_and_an_import_start_no_video(tmp_path, name, text):
    assert gaps(tmp_path, name, text)[0] == []


def test_a_script_in_which_nothing_was_found_still_counts_as_not_read(tmp_path):
    assert gaps(tmp_path, "scripts/video.sh", "#!/bin/bash\nls\n") == ([], ["code1.not_read_deployment"])


def test_many_places_of_one_file_are_one_gap_with_their_number(tmp_path):
    named, _ = gaps(tmp_path, "a.py", "x = [\n" + " 'rtsp://192.0.2.5/a',\n" * 3000 + "]\n")
    assert len(named) == 1 and "3000 places" in named[0]["text"] and named[0]["source"]["lines"] == [2, 2]

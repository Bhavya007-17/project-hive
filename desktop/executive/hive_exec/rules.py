"""Every constant that is not a margin. Each carries its source; "chosen" means chosen by us, a guess.

Numbers of the robots' limits are margins (hive.margins/v1), never constants here.
"""

APP_ORIGINS = ("http://127.0.0.1:8780", "http://localhost:8780")  # the app, through Caddy
HOSTS = ("127.0.0.1:8780", "localhost:8780", "127.0.0.1:8788", "localhost:8788")  # Caddy passes the browser's Host on
PORT = 8788  # flowchart, block executive
AGENT_PORTS = {"rover": 8801, "mule": 8802, "drone": 8803}  # by the first part of the robot id; contracts/executive/routes.json
GATEWAY_PORTS = {"rover": 8811, "mule": 8812, "drone": 8813}  # contracts/gateway/routes.json
COMPOSER_URL = "http://127.0.0.1:8789"  # contracts/onboarding/routes.json

WORLD_TIMEOUT_S = 1.0  # chosen; M-cancel-answer is 1 s too
AGENT_TIMEOUT_S = 1.0  # chosen
TICK_S = 1.0  # chosen

PLAN_TOKENS = 32_000  # chosen
PLAN_OUTPUT_TOKENS = 16_000  # chosen
PLAN_TEMPERATURE = 0.2  # the setting of the team's earlier planner, kept
CHARS_PER_TOKEN = 3.2  # the same

MAX_GOAL_CHECKS = 4  # decided by the lead, 25 December 2026
MAX_STAGE_TASKS = 16  # the same
MAX_STAGES = 4  # chosen
MAX_PLAN_TASKS = 40  # decided by the lead, 25 December 2026
OBJECT_WORDS = 6  # contracts/perception/srv/RunFilter.srv: "at most six words"
OBJECT_CHARS = 32  # chosen

PRE_WAIT_S = 10.0  # how long a before-check may wait for fresh data; guessed
PERSON_WAIT_S = 60.0  # how long after "Done" the check of a person step may stay open; guessed
ASIDE_S = 60.0  # how long a robot may take to get out of the way of another one; guessed
CLOCK_SLACK_S = 2.0  # data may be stamped this far ahead of our clock; guessed
GRANT_SETTLE_S = 2.0  # a heartbeat this young may not list a new grant yet; guessed

PATH_HALF_WIDTH_M = 0.35  # contracts/mission/mission.jsonl, write_plan
PATH_Z_M = 0.6
PATH_VALID_S = 180.0
LOOK_HALF_WIDTH_M = 0.5  # the same
LOOK_Z_M = 2.5
LOOK_VALID_S = 240.0
EXPECTED_VALID_S = 300.0  # the same
HANDOFF_VALID_S = 900.0  # the same
DOCK_CLOSE_M = 0.25  # guessed from the one example in mission.jsonl

RELATION_CONFIDENCE = 0.9  # mission.jsonl, get_relations
CLOSE_TIMEOUT_S = 120.0  # contracts/perception/topics.json: the caller of close_mission waits up to 120 s
DISK_WAIT_S = 10.0  # how long the end of a mission waits for a disk that does not take its row; guessed

ENVELOPE_NAME = "envelope"  # operator_name of an approval made by code
ARENA_BOXES = 6  # decision 9 of the project file: one red box and five gray ones

CHECKS_VERSION = "checks@1"
ARENA_RULES = "arena-rules@1"
ENVELOPE_RULES = "envelope@1"

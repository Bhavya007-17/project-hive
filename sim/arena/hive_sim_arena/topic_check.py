"""Compares the running topics of one robot with contracts/gateway/topics.json: name, type, delivery setting and rate."""

import json
import time
from collections import defaultdict
from pathlib import Path

import rclpy
from diagnostic_msgs.msg import DiagnosticArray
from rclpy.action import get_action_names_and_types
from rclpy.executors import SingleThreadedExecutor
from rclpy.parameter import Parameter
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from rosidl_runtime_py.utilities import get_message
from tf2_msgs.msg import TFMessage

RATE_TOLERANCE = 0.1  # share of the rate in the list. Guess from site/notes/software/onboard.md
SILENCE_S = 0.5  # guess: so much longer than one message apart a topic may be silent at the start and the end
LOOKING_S = 20  # guess: so long it waits for names that are not there yet
DESKTOP_BUS = "42"

ANY_SENDER = QoSProfile(
    depth=1000, reliability=ReliabilityPolicy.BEST_EFFORT
)  # deep, so that a hiccup here loses nothing
KEPT = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)


def rows_of(topics_file, robot):
    rows = json.loads(Path(topics_file).read_text(encoding="utf-8"))
    return [row for row in rows if row["name"].startswith(f"/{robot}/")]


def reason_to_skip(row, robot, skip):
    if row["bus"] == DESKTOP_BUS:
        return "made on the desktop, not by the robot"
    if "<node>" in row["name"]:
        return "every ROS program has it, there is no single name to look for"
    return skip.get(row["name"].removeprefix(f"/{robot}/"))


def rate_hz(times_s):
    """0 when there are too few messages to tell."""
    if len(times_s) < 3 or times_s[-1] <= times_s[0]:
        return 0.0
    return (len(times_s) - 1) / (times_s[-1] - times_s[0])


def rate_is_right(measured_hz, listed_hz):
    return abs(measured_hz - listed_hz) <= RATE_TOLERANCE * listed_hz


def is_kept(row):
    """A program that comes late still gets the last message of such a topic."""
    return "transient local" in row.get("qos", "")


def delivery(reliability, durability):
    """In the words of the list. How many messages a sender keeps for its listeners is not told over the network."""
    return ("reliable" if reliability == ReliabilityPolicy.RELIABLE else "best effort") + (
        ", transient local" if durability == DurabilityPolicy.TRANSIENT_LOCAL else ""
    )


def other_delivery(row, senders):
    """What the senders set differently from the row, or None. With another setting a program that hears the simulated
    robot may hear nothing from the real one."""
    if "qos" not in row:
        return None
    listed = row["qos"].partition(", keep last")[0]
    sent = {(sender.node_name, delivery(sender.qos_profile.reliability, sender.qos_profile.durability)) for sender in senders}
    other = [f"{name} sends {how}" for name, how in sorted(sent) if how != listed]
    return f"{', '.join(other)}, the list says {listed}" if other else None


def seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def stamps(message, arrival_s):
    """(what, time) pairs. Several programs share tf and diagnostics, so there each frame and each driver counts alone."""
    if isinstance(message, TFMessage):
        return [(one.child_frame_id, seconds(one.header.stamp)) for one in message.transforms]
    if isinstance(message, DiagnosticArray):
        return [(status.name, seconds(message.header.stamp)) for status in message.status]
    return [("", seconds(message.header.stamp) if hasattr(message, "header") else arrival_s)]


def check_topics(topics_file, robot, domain, frames, skip=None, renamed=None, measure_s=5.0, limit_s=120.0):
    """Returns one (row name, state, text) per row of the robot and prints them. The states:

    "ok"
    "wrong"
    "delivery": not wrong, but a sender has another delivery setting than the row. Some programs cannot be set.
    "silent": a sender with the right type is there, but nothing came. Only for topics that speak on a change.
    "skipped"

    frames: the child frames that have to come in the robot's tf. skip: {name without the robot: reason}, for rows the
    simulation cannot have. renamed: {name without the robot: name on the robot}. Rates are measured over measure_s of
    simulation time, limit_s is real time. A health report may keep its rate in real time instead.
    RuntimeError when not exactly one program sends /clock in the domain."""
    rows, skip, renamed = rows_of(topics_file, robot), skip or {}, renamed or {}
    if not rows:
        raise ValueError(f"no row for {robot} in {topics_file}")
    known = {row["name"].removeprefix(f"/{robot}/") for row in rows}
    if unknown := (set(skip) | set(renamed)) - known:
        raise ValueError(f"not in the list of topics: {sorted(unknown)}")

    results, to_check = [], {}
    for row in rows:
        if reason := reason_to_skip(row, robot, skip):
            results.append((row["name"], "skipped", reason))
        else:
            to_check[renamed.get(row["name"].removeprefix(f"/{robot}/"), row["name"])] = row

    context = rclpy.Context()
    rclpy.init(context=context, domain_id=domain)
    try:
        node = rclpy.create_node(
            "topic_check", context=context, parameter_overrides=[Parameter("use_sim_time", value=True)]
        )
        executor = SingleThreadedExecutor(context=context)
        executor.add_node(node)
        try:
            results += _compare(node, executor, to_check, set(frames), measure_s, time.monotonic() + limit_s)
        finally:
            executor.shutdown()
            node.destroy_node()
    finally:
        rclpy.shutdown(context=context)
    for name, state, text in results:
        print(f"{state:9}{name}: {text}")
    return results


def _found(node, name, row):
    """Types under which the row runs now. A topic counts only with a program on the robot's side."""
    if row["kind"] == "action":
        return dict(get_action_names_and_types(node)).get(name, [])
    if row["kind"] == "service":
        return dict(node.get_service_names_and_types()).get(name, [])
    from_robot = row["direction"] == "robot to desktop"
    ends = node.get_publishers_info_by_topic(name) if from_robot else node.get_subscriptions_info_by_topic(name)
    return sorted({end.topic_type for end in ends})


def _refuse_other_than_one_clock(node):
    senders = sorted(
        f"{sender.node_namespace.rstrip('/')}/{sender.node_name}"
        for sender in node.get_publishers_info_by_topic("/clock")
    )
    if len(senders) != 1:
        count = f"{len(senders)} programs send" if senders else "no program sends"
        where = f"ROS domain {node.context.get_domain_id()}"
        raise RuntimeError(f"{count} /clock in {where}: {', '.join(senders)}. It must be exactly one.")


def _compare(node, executor, to_check, frames, measure_s, end):
    def spin_until(condition):
        while not condition() and time.monotonic() < end:
            executor.spin_once(timeout_sec=0.05)
        return condition()

    looking_until = min(end, time.monotonic() + LOOKING_S)
    spin_until(lambda: all(_found(node, *item) for item in to_check.items()) or time.monotonic() > looking_until)
    types = {name: _found(node, name, row) for name, row in to_check.items()}

    def now():
        return node.get_clock().now().nanoseconds * 1e-9

    heard = {name: defaultdict(list) for name in to_check}
    arrived = {name: defaultdict(list) for name in to_check}  # the same messages in real time

    def listen(name, how):
        def hear(message):
            for what, at_s in stamps(message, now()):
                heard[name][what].append(at_s)
                arrived[name][what].append(time.monotonic())

        node.create_subscription(get_message(types[name][0]), name, hear, how)

    listening = [
        name
        for name, row in to_check.items()
        if types[name] == [row["type"]] and row["kind"] == "topic" and row["direction"] == "robot to desktop"
    ]
    for name in listening:
        listen(name, KEPT if is_kept(to_check[name]) else ANY_SENDER)
    with_rate = [name for name in listening if "rate_hz" in to_check[name]]
    if not spin_until(lambda: now() > 0):
        _refuse_other_than_one_clock(node)
        raise TimeoutError("/clock does not tick, so no rate can be measured")
    connected_until = min(end, time.monotonic() + 2)  # a new subscription needs a moment before it hears anything
    spin_until(lambda: all(heard[name] for name in with_rate) or time.monotonic() > connected_until)
    for name in with_rate:
        heard[name].clear()
        arrived[name].clear()
    _refuse_other_than_one_clock(node)
    start = now()
    measured = spin_until(lambda: now() - start >= measure_s)
    _refuse_other_than_one_clock(node)  # before the time-out, because two clocks can also cause that
    if not measured:
        raise TimeoutError(f"the simulation ran only {now() - start:.1f} of {measure_s} s")
    window = start, now()
    # A second sender may have shown up later than the first one.
    types = {name: sorted({*types[name], *_found(node, name, row)}) for name, row in to_check.items()}
    results = []
    for name, row in to_check.items():
        state, text = _judge(row, types[name], heard[name], arrived[name], frames, window)
        other = other_delivery(row, node.get_publishers_info_by_topic(name)) if name in listening else None
        if other and state != "wrong":
            state, text = "delivery", f"{other}; {text}"
        results.append((row["name"], state, text))
    return results


def _judge(row, types, heard, arrived, frames, window):
    if not types:
        return "wrong", "not there"
    if types != [row["type"]]:
        return "wrong", f"type {', '.join(types)} instead of {row['type']}"
    if row["kind"] != "topic":
        return "ok", row["type"]
    if row["direction"] != "robot to desktop":
        return "ok", f"{row['type']}, the rate is up to the sender"
    if "rate_hz" not in row:
        if heard:
            return "ok", f"{row['type']}, a message came, no rate in the list"
        if is_kept(row):
            return "wrong", "no message was kept for a late listener"
        return "silent", f"{row['type']}, it speaks on a change and nothing came, so only its name and type are checked"
    if not heard:
        return "wrong", "no message came"
    if row["type"] == "tf2_msgs/msg/TFMessage" and (missing := frames - heard.keys()):
        return "wrong", f"missing: {', '.join(sorted(missing))}"
    allowed_s = 1 / row["rate_hz"] + SILENCE_S
    for what, times in sorted(heard.items()):
        silent_s = max(times[0] - window[0], window[1] - times[-1])
        if silent_s > allowed_s:
            return "wrong", f"{what} silent for {silent_s:.1f} s at the start or the end".strip()
    rates = {what: rate_hz(times) for what, times in heard.items()}
    wrong = {what: rate for what, rate in rates.items() if not rate_is_right(rate, row["rate_hz"])}
    if row["type"] == "diagnostic_msgs/msg/DiagnosticArray":
        # twist_mux sends its health by the computer's clock. In a slow simulation that looks too often.
        real_rates = {what: rate_hz(times) for what, times in arrived.items()}
        wrong = {what: rate for what, rate in wrong.items() if not rate_is_right(real_rates[what], row["rate_hz"])}
    shown = ", ".join(f"{what} {rate:.1f} Hz".strip() for what, rate in sorted((wrong or rates).items()))
    return ("wrong" if wrong else "ok"), f"{shown}, the list says {row['rate_hz']} Hz"

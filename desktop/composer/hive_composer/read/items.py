"""What the parsers find. Plain records; a value that the code does not settle goes on the unclear list."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Switch:
    """An `if` around a call that one setting of the node decides alone."""

    condition: str  # its text
    setting: str  # the name
    wanted: bool  # the call runs when the setting has this value


@dataclass(frozen=True)
class Interface:
    """One call that makes a topic, service, action or parameter. One entry for each call, never merged by name."""

    channel: str  # topic, service, action or parameter
    direction: str  # publisher, subscriber, server, client or declare
    name: str  # as written in the code; "" when it is built at run time, then `written` says how
    type: str  # package/msg/Name, or "" for a parameter
    package: str
    source: dict
    written: str = ""  # the expression of a name that is not a text in the code
    default: object = None  # of a parameter, only when it is a literal
    condition: str = ""  # the text of the if it stands under, so a setting may switch it off
    node: str = ""  # of a parameter, only when a parameter file names it
    holder: str = ""  # of a publisher: the variable that keeps it, such as image_pub
    qos: str = ""  # reliable or best_effort, when the call says it
    also: tuple = ()  # further sources, such as the line of the constant that holds the name
    switches: tuple[Switch, ...] = ()  # the `if`s inside `condition`, from the inside out, that settings decide
    named_by: str = ""  # the setting of the same node whose value is the name, when the code has no name


@dataclass(frozen=True)
class Unclear:
    id: str
    what: str  # the name or expression that the code does not settle
    why: str
    package: str
    source: dict


@dataclass(frozen=True)
class LaunchNode:
    package: str
    executable: str
    name: str
    namespace: str
    remaps: tuple[tuple[str, str, dict], ...]  # from, to, the line that says so
    # in the order of the launch file, since the last one counts: name, literal value or None, source.
    # A parameter file has the name None and its path, or "", as the value.
    parameters: tuple[tuple[str | None, object, dict], ...]
    condition: str
    source: dict
    launch_file: str
    what: str = "node"  # node, component or include
    file: str = ""  # of an include: the path as the code writes it
    group: str = ""  # what a launch group around it sets: a namespace or a rename that is not applied
    arguments: tuple[str, ...] = ()  # a word that nobody can read is its code in braces, as in name, namespace, remaps
    unstarted: bool = False  # built, and not seen in anything that the file gives back


@dataclass(frozen=True)
class Package:
    name: str
    version: str
    license: str
    dependencies: tuple[tuple[str, str, dict], ...]  # name, tag, source
    input: str
    folder: str  # of its package.xml, from the top of the input; "" for the top itself
    source: dict


@dataclass(frozen=True)
class Actuator:
    joint: str
    commands: tuple[str, ...]
    states: tuple[str, ...]
    hardware: tuple[str, ...]  # the plugins that may move it; one, unless a condition chooses between several
    package: str
    source: dict


@dataclass(frozen=True)
class Joint:
    name: str
    type: str
    parent: str
    child: str
    limits: dict  # lower, upper (rad or m), velocity (rad/s or m/s), effort (N*m or N)
    origin: dict  # xyz and rpy as written
    source: dict  # of the joint tag
    limit_source: dict | None = None
    axis: tuple = ()


@dataclass(frozen=True)
class Stamp:
    """A frame or an encoding that a program writes into the messages that one of its publishers sends."""

    kind: str  # frame or encoding
    value: str  # "" when the code builds it at run time, then `written` says how
    written: str
    holder: str  # the variable of the publisher
    package: str
    source: dict


@dataclass(frozen=True)
class Broadcast:
    """A frame that the code puts into tf itself, under no condition that the reader can see."""

    child: str  # "" when the code builds it at run time, then `written` says how
    written: str
    parent: str  # in braces when it is not a plain word
    source: dict


@dataclass(frozen=True)
class Sensor:
    """A sensor that a body file declares for a simulator."""

    name: str
    type: str
    link: str
    encoding: tuple  # (format, source) or ()
    topic: str  # as the body file names it
    package: str
    source: dict


@dataclass(frozen=True)
class MavMessage:
    name: str
    direction: str  # publishes or subscribes
    command: str  # MAV_CMD_..., when the message carries one
    package: str
    source: dict
    condition: str = ""


@dataclass
class Found:
    packages: list = field(default_factory=list)
    interfaces: list = field(default_factory=list)
    launch: list = field(default_factory=list)
    launch_args: list = field(default_factory=list)  # name, default or None, source
    links: list = field(default_factory=list)  # name, source
    joints: list = field(default_factory=list)
    settings: list = field(default_factory=list)  # name, value, package, source, node: every entry of a parameter file
    for_all: list = field(default_factory=list)  # names of settings that something gives to nodes that are not worked out, "" for a name that is not read
    lost: set = field(default_factory=set)  # names that stand in a parameter file that nobody can read, each without its group
    commands: list = field(default_factory=list)  # LaunchNode: what a command gives a program. It does not count as started
    environment: list = field(default_factory=list)  # variable, value, package, source
    programs: list = field(default_factory=list)  # package name, program, files, source
    actuators: list = field(default_factory=list)
    messages: list = field(default_factory=list)  # MAVLink
    guarded: dict = field(default_factory=dict)  # (input, file, link or joint, name): the xacro condition around it
    firmware: list = field(default_factory=list)  # (version, source) that a parameter export states
    stamps: list = field(default_factory=list)
    broadcasts: list = field(default_factory=list)
    sensors: list = field(default_factory=list)
    hints: dict = field(default_factory=dict)  # PX4 parameter: what its release says about it
    unclear: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    skipped_joint_tags: int = 0

    def unsettled(self, what: str, why: str, package: str, source: dict) -> None:
        ident = f"unclear.{len(self.unclear) + 1}"
        self.unclear.append(Unclear(ident, what, why, package, source))

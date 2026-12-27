"""Turns a room into a Gazebo world."""

from hive_sim_arena import rooms

FLOOR_COLOR = (0.75, 0.75, 0.72)
WALL_COLOR = (0.85, 0.85, 0.80)
TAPE_COLOR = (0.90, 0.75, 0.10)
PAD_BLUE = (0.02, 0.12, 0.80)
PAD_WHITE = (1.0, 1.0, 1.0)
# In a gray picture (0.299 red + 0.587 green + 0.114 blue) both look the same. Measured in test/test_colors.py.
RED = (0.80, 0.05, 0.05)
GRAY = (0.166, 0.166, 0.166)

WALL_THICKNESS_M = 0.1
TAPE_WIDTH_M = 0.05
STROKE_M = 0.08
RING_DIAMETER_M = 0.90
H_HEIGHT_M = 0.50
H_WIDTH_M = 0.40
LAYER_M = 0.001  # markings are thin layers without collision, so nothing drives over an edge

# With one plug-in of its own, a world loses the ones from the server's settings. So all that PX4 needs are here.
HEAD = f"""<?xml version="1.0"?>
<sdf version="1.9">
<world name="{rooms.WORLD}">
<physics name="2ms" type="ignored"><max_step_size>0.002</max_step_size><real_time_factor>1.0</real_time_factor></physics>
<plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
<plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
<plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
<plugin filename="gz-sim-contact-system" name="gz::sim::systems::Contact"/>
<plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>
<plugin filename="gz-sim-air-pressure-system" name="gz::sim::systems::AirPressure"/>
<plugin filename="gz-sim-air-speed-system" name="gz::sim::systems::AirSpeed"/>
<plugin filename="gz-sim-apply-link-wrench-system" name="gz::sim::systems::ApplyLinkWrench"/>
<plugin filename="gz-sim-navsat-system" name="gz::sim::systems::NavSat"/>
<plugin filename="gz-sim-magnetometer-system" name="gz::sim::systems::Magnetometer"/>
<plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors"><render_engine>ogre2</render_engine></plugin>
<gravity>0 0 -9.8</gravity>
<magnetic_field>6e-06 2.3e-05 -4.2e-05</magnetic_field>
<atmosphere type="adiabatic"/>
<spherical_coordinates>
  <surface_model>EARTH_WGS84</surface_model>
  <world_frame_orientation>ENU</world_frame_orientation>
  <latitude_deg>47.397971057728974</latitude_deg>
  <longitude_deg>8.546163739800146</longitude_deg>
  <elevation>0</elevation>
</spherical_coordinates>
<scene><ambient>0.5 0.5 0.5 1</ambient><background>0.7 0.7 0.7 1</background><shadows>false</shadows><grid>false</grid></scene>
<light type="directional" name="lamp">
  <pose>0 0 10 0 0 0</pose><cast_shadows>false</cast_shadows><intensity>1.0</intensity>
  <diffuse>0.8 0.8 0.8 1</diffuse><specular>0 0 0 1</specular><direction>0.3 0.2 -0.9</direction>
</light>
"""


def numbers(*values):
    return " ".join(f"{value:.6g}" for value in values)


def material(color):
    rgb = numbers(*color)
    return f"<material><ambient>{rgb} 1</ambient><diffuse>{rgb} 1</diffuse><specular>0 0 0 1</specular></material>"


def box_shape(size):
    return f"<geometry><box><size>{numbers(*size)}</size></box></geometry>"


def cylinder_shape(diameter, height):
    return f"<geometry><cylinder><radius>{numbers(diameter / 2)}</radius><length>{height}</length></cylinder></geometry>"


def visual(name, shape, color, place=(0, 0, 0)):
    return f'<visual name="{name}"><pose>{numbers(*place)} 0 0 0</pose>{shape}{material(color)}</visual>'


def fixed_model(name, inside, place=(0, 0, 0)):
    return (
        f'<model name="{name}"><static>true</static><pose>{numbers(*place)} 0 0 0</pose>'
        f'<link name="link">{inside}</link></model>\n'
    )


def floor():
    shape = "<geometry><plane><normal>0 0 1</normal><size>40 40</size></plane></geometry>"
    return fixed_model("floor", f'<collision name="floor">{shape}</collision>' + visual("floor", shape, FLOOR_COLOR))


def walls():
    (x0, x1), (y0, y1) = rooms.WALL_X_M, rooms.WALL_Y_M
    t, h = WALL_THICKNESS_M, rooms.WALL_HEIGHT_M
    middle_x, middle_y, long_x, long_y = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0 + 2 * t, y1 - y0
    sides = {
        "wall_back": ((x0 - t / 2, middle_y, h / 2), (t, long_y, h)),
        "wall_front": ((x1 + t / 2, middle_y, h / 2), (t, long_y, h)),
        "wall_right": ((middle_x, y0 - t / 2, h / 2), (long_x, t, h)),
        "wall_left": ((middle_x, y1 + t / 2, h / 2), (long_x, t, h)),
    }
    return "".join(
        fixed_model(
            name,
            f'<collision name="wall">{box_shape(size)}</collision>' + visual("wall", box_shape(size), WALL_COLOR),
            place,
        )
        for name, (place, size) in sides.items()
    )


def home_square():
    """Tape on the floor. Its outer edge is the edge of the home square."""
    size, tape = rooms.HOME_SIZE_M, TAPE_WIDTH_M
    edge = (size - tape) / 2
    strips = {
        "front": ((edge, 0), (tape, size)),
        "back": ((-edge, 0), (tape, size)),
        "left": ((0, edge), (size, tape)),
        "right": ((0, -edge), (size, tape)),
    }
    return fixed_model(
        "home_square",
        "".join(
            visual(name, box_shape((*strip, LAYER_M)), TAPE_COLOR, (*place, LAYER_M / 2))
            for name, (place, strip) in strips.items()
        ),
    )


def landing_pad():
    """Blue square with a white ring and a white H. The ring is a white disk with a smaller blue disk on it."""
    size = rooms.PAD_SIZE_M
    side = (H_WIDTH_M - STROKE_M) / 2
    layers = [
        ("sheet", box_shape((size, size, LAYER_M)), PAD_BLUE, (0, 0), 1),
        ("ring", cylinder_shape(RING_DIAMETER_M, LAYER_M), PAD_WHITE, (0, 0), 2),
        ("inside_ring", cylinder_shape(RING_DIAMETER_M - 2 * STROKE_M, LAYER_M), PAD_BLUE, (0, 0), 3),
        ("h_left", box_shape((H_HEIGHT_M, STROKE_M, LAYER_M)), PAD_WHITE, (0, side), 4),
        ("h_right", box_shape((H_HEIGHT_M, STROKE_M, LAYER_M)), PAD_WHITE, (0, -side), 4),
        ("h_bar", box_shape((STROKE_M, H_WIDTH_M - 2 * STROKE_M, LAYER_M)), PAD_WHITE, (0, 0), 4),
    ]
    return fixed_model(
        "landing_pad",
        "".join(visual(name, shape, color, (*xy, (n - 0.5) * LAYER_M)) for name, shape, color, xy, n in layers),
        (*rooms.PAD_CENTER_M, 0),
    )


def test_box(box):
    size, mass = rooms.BOX_SIZE_M, rooms.BOX_MASS_KG
    inertia = numbers(mass * size**2 / 6)
    shape = box_shape((size,) * 3)
    color = RED if box["name"] == "red_box" else GRAY
    return (
        f'<model name="{box["name"]}"><pose>{numbers(box["x_m"], box["y_m"], box["z_m"])} 0 0 {box["yaw_rad"]}</pose>'
        f'<link name="link"><inertial><mass>{mass}</mass><inertia><ixx>{inertia}</ixx><iyy>{inertia}</iyy>'
        f"<izz>{inertia}</izz><ixy>0</ixy><ixz>0</ixz><iyz>0</iyz></inertia></inertial>"
        f'<collision name="box">{shape}</collision>{visual("box", shape, color)}</link></model>\n'
    )


def world_sdf(room):
    boxes = "".join(test_box(box) for box in room["boxes"])
    return HEAD + floor() + walls() + home_square() + landing_pad() + boxes + "</world>\n</sdf>\n"

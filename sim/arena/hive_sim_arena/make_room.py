"""ros2 run hive_sim_arena make_room --seed 7 --out <folder>: writes hive_arena.sdf and room.json."""

import argparse
import json
from pathlib import Path

from hive_sim_arena.rooms import make_room
from hive_sim_arena.world import world_sdf


def write_room(seed, folder):
    """Writes both files and returns their paths: the world, then the list of box places."""
    room = make_room(seed)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    world_file, room_file = folder / "hive_arena.sdf", folder / "room.json"
    world_file.write_text(world_sdf(room), encoding="utf-8", newline="\n")
    room_file.write_text(json.dumps(room, indent=1) + "\n", encoding="utf-8", newline="\n")
    return world_file, room_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1, help="number of the room")
    parser.add_argument("--out", required=True, help="folder for the two files")
    arguments = parser.parse_args()
    for path in write_room(arguments.seed, arguments.out):
        print(path)


if __name__ == "__main__":
    main()

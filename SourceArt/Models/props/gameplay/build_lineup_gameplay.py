import pathlib
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import gameplay_common as common

ITEM_FLOAT_HEIGHT = 0.46
FULL_SNOWBALL_DIAMETER = 1.28


def append_collection(blend_path, collection_name):
    with bpy.data.libraries.load(str(blend_path), link=False) as (source, target):
        target.collections = [collection_name]
    return target.collections[0]


def main():
    scene = common.start_scene()
    group = common.GROUP_DIRECTORY
    models = common.MODELS_DIRECTORY
    camera = common.build_preview_stage(scene, width=1800, height=900)
    shot_collection = common.create_collection(scene, "LineUp")

    def place(blend_path, collection_name, offset, uniform_scale=1.0, rotation_degrees=0.0):
        collection = append_collection(blend_path, collection_name)
        common.place_copies(list(collection.objects), shot_collection, Vector(offset), uniform_scale, rotation_degrees)

    place(group / "IceHole.blend", "IceHole", (-4.75, 0.3, 0.0))
    place(group / "GeyserVent.blend", "GeyserVent", (-2.25, 0.3, 0.0))
    place(group / "SlalomPoles.blend", "SlalomPoleRed", (-0.85, 0.5, 0.0))
    place(group / "SlalomPoles.blend", "SlalomPoleBlue", (-0.3, -0.3, 0.0))
    place(models / "player" / "Player.blend", "Player", (0.6, -0.1, 0.0), common.PLAYER_IMPORT_SCALE)
    place(
        models / "snowman" / "Snowman.blend", "Snowball",
        (1.95, 0.1, FULL_SNOWBALL_DIAMETER / 2), FULL_SNOWBALL_DIAMETER,
    )
    pickup_names = ["PickupGrapplingHook", "PickupWaterBalloon", "PickupRainbowScarf", "PickupSlingshot", "PickupBomb"]
    pickup_positions = [(3.35, 0.9), (4.5, 0.9), (5.65, 0.9), (3.9, -0.5), (5.05, -0.5)]
    for pickup_name, (position_x, position_y) in zip(pickup_names, pickup_positions):
        place(group / "Pickups.blend", "PickupBase", (position_x, position_y, 0.0))
        place(group / "Pickups.blend", pickup_name, (position_x, position_y, ITEM_FLOAT_HEIGHT))

    target = Vector((0.1, 0.2, 0.75))
    common.render_shot(scene, camera, group / "lineup-gameplay.png", target, 6.0, 12.0, 31.0)
    common.render_shot(scene, camera, group / "lineup-gameplay-game.png", target, 0.0, 50.0, 31.0)


main()

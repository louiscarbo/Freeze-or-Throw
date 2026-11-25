import pathlib
import sys

from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import landmarks_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent
MODELS_DIRECTORY = OUTPUT_DIRECTORY.parent.parent

PLACEMENTS = [
    ("Igloo.blend", "Igloo", Vector((-6.4, 0.9, 0.0)), 1.0, -22.0),
    ("Campfire.blend", "Campfire", Vector((-1.7, -0.3, 0.0)), 1.0, 0.0),
    ("Campfire.blend", "LogSeat", Vector((-2.75, 0.35, 0.0)), 1.0, -62.0),
    ("Campfire.blend", "LogSeat", Vector((-1.2, 0.85, 0.0)), 1.0, 14.0),
    ("IceFishing.blend", "IceFishing", Vector((3.5, -0.4, 0.0)), 1.0, 0.0),
    ("SnowFort.blend", "SnowFort", Vector((7.4, 0.5, 0.0)), 1.0, 8.0),
]
PLAYER_POSITION = Vector((0.45, -0.3, 0.0))
SNOWBALL_POSITION = Vector((1.7, -0.5, common.FULL_SNOWBALL_DIAMETER / 2))


def main():
    scene = common.new_scene()
    loaded_collections = {}
    for blend_name, collection_name, offset, uniform_scale, rotation_degrees in PLACEMENTS:
        key = (blend_name, collection_name)
        if key not in loaded_collections:
            loaded_collections[key] = common.append_collection(OUTPUT_DIRECTORY / blend_name, collection_name)
        common.place_collection_copy(scene, loaded_collections[key], offset, uniform_scale, rotation_degrees)

    player_collection = common.append_collection(MODELS_DIRECTORY / "player" / "Player.blend", "Player")
    common.place_collection_copy(scene, player_collection, PLAYER_POSITION, common.PLAYER_IMPORT_SCALE, 12.0)
    snowball_collection = common.append_collection(MODELS_DIRECTORY / "snowman" / "Snowman.blend", "Snowball")
    common.place_collection_copy(scene, snowball_collection, SNOWBALL_POSITION, common.FULL_SNOWBALL_DIAMETER, 40.0)

    camera = common.build_preview_stage(scene, width=1800, height=900)
    common.render_shot(scene, camera, OUTPUT_DIRECTORY / "lineup-landmarks.png", Vector((0.7, 0.0, 0.95)), 0.0, 15.0, 45.0)
    common.render_shot(scene, camera, OUTPUT_DIRECTORY / "lineup-landmarks-game.png", Vector((0.7, 0.2, 0.4)), 0.0, 50.0, 47.0)


main()

import math
import pathlib
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_boat
import build_ice_floes
import build_jetty
import build_rocks
import build_signpost
import build_skis
import build_sled
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent
SHORE_POSITION = 2.3

PLACEMENTS = {
    "RockSmall": ((-8.5, -1.3, 0.0), 0.0),
    "RockMedium": ((-7.1, -1.2, 0.0), 0.0),
    "Sled": ((-2.3, -1.3, 0.0), 40.0),
    "Skis": ((-0.4, -1.1, 0.0), 0.0),
    "Signpost": ((1.2, -1.0, 0.0), 0.0),
    "RockLarge": ((-7.3, 1.9, 0.0), 0.0),
    "RockCluster": ((-4.0, 1.9, 0.0), 0.0),
    "Jetty": ((3.55, 1.7, 0.0), 90.0),
    "RowingBoat": ((6.1, -2.3, 0.0), 78.0),
    "IceFloeSmall": ((3.1, -1.4, 0.0), 0.0),
    "IceFloeMedium": ((8.9, -2.0, 0.0), 0.0),
    "IceFloeLarge": ((9.0, 2.4, 0.0), 0.0),
}


def place_collection(collection, position, turn_degrees, uniform_scale=1.0):
    placement = (
        Matrix.Translation(Vector(position))
        @ Matrix.Rotation(math.radians(turn_degrees), 4, "Z")
        @ Matrix.Scale(uniform_scale, 4)
    )
    for scene_object in collection.objects:
        scene_object.matrix_world = placement @ scene_object.matrix_world


def append_collection(scene, blend_path, collection_name):
    with bpy.data.libraries.load(str(blend_path), link=False) as (source, target):
        target.collections = [collection_name]
    collection = target.collections[0]
    scene.collection.children.link(collection)
    return collection


def main():
    scene = common.start_scene()
    collections = {}
    for module in (build_rocks, build_ice_floes, build_jetty, build_boat, build_sled, build_skis, build_signpost):
        collections.update(module.build_all(scene))
    bpy.context.view_layer.update()
    for name, (position, turn_degrees) in PLACEMENTS.items():
        place_collection(collections[name], position, turn_degrees)

    player = append_collection(scene, common.MODELS_DIRECTORY / "player" / "Player.blend", "Player")
    snowball = append_collection(scene, common.MODELS_DIRECTORY / "snowman" / "Snowman.blend", "Snowball")
    snowman = append_collection(scene, common.MODELS_DIRECTORY / "snowman" / "Snowman.blend", "Snowman")
    bpy.context.view_layer.update()
    for scene_object in list(player.objects) + list(snowball.objects) + list(snowman.objects):
        scene_object.hide_render = False
        scene_object.hide_viewport = False
    place_collection(player, (-5.6, -1.3, 0.0), 0.0, common.PLAYER_IMPORT_SCALE)
    place_collection(
        snowball, (-4.2, -1.3, common.FULL_SNOWBALL_DIAMETER / 2), 30.0, common.FULL_SNOWBALL_DIAMETER
    )
    place_collection(snowman, (-1.2, 1.9, 0.0), 0.0, common.PLAYER_IMPORT_SCALE)

    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY, stage_scale=4.0)
    stage.set_ground("snow")
    common.add_flat_plane(stage.collection, "LineupWater", common.WATER_GROUND_HEX, SHORE_POSITION, 88.0, -56.0, 11.5, 0.004)
    target = Vector((0.7, 0.2, 0.6))
    stage.render("lineup-nature.png", target, 0.0, 17.0, 47.0, width=1800, height=900)
    stage.render("lineup-nature-game.png", Vector((0.7, 0.0, 0.3)), 0.0, 50.0, 47.0, width=1800, height=900)


if __name__ == "__main__":
    main()

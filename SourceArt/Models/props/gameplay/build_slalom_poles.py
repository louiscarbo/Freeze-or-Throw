import math
import pathlib
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import gameplay_common as common

POLE_SIDES = 10
POLE_HEIGHT = 2.3
SHAFT_RADIUS = 0.08
COLLAR_RADIUS = 0.095
SOCKET_TOP = 0.05
HINGE_TOP = 0.17
COLLAR_TOP = 0.43
SPRING_RIB_COUNT = 3
GRAPPLE_ANCHOR_HEIGHT = 2.0
PLAYER_RED = "#C9463D"


def build_fixed_part(collection):
    builder = common.MeshBuilder(["Snow", "Charcoal", "Metal"])
    common.add_lathe(
        builder, [(0.32, 0.0), (0.24, 0.06), (0.15, 0.055), (0.085, 0.015)], POLE_SIDES, "Snow", jitter=0.09, seed=5,
    )
    for vertex in builder.mesh.verts:
        vertex.co.z = max(vertex.co.z, 0.0)
    common.add_lathe(builder, [(0.085, 0.0), (0.085, SOCKET_TOP), (0.05, SOCKET_TOP)], POLE_SIDES, "Charcoal")
    rib_height = (HINGE_TOP - SOCKET_TOP) / SPRING_RIB_COUNT
    spring_profile = []
    for rib_index in range(SPRING_RIB_COUNT):
        rib_bottom = SOCKET_TOP + rib_index * rib_height
        spring_profile.append((0.052, rib_bottom))
        spring_profile.append((0.07, rib_bottom + rib_height / 2))
    spring_profile.append((0.052, HINGE_TOP))
    common.add_lathe(builder, spring_profile, POLE_SIDES, "Metal")
    return common.finish_object("Pole", builder, collection)


def build_shaft(collection, colour_material):
    builder = common.MeshBuilder(["PoleCollar", colour_material])
    common.add_lathe(
        builder,
        [(0.0, HINGE_TOP), (COLLAR_RADIUS, HINGE_TOP), (COLLAR_RADIUS, COLLAR_TOP), (SHAFT_RADIUS, COLLAR_TOP)],
        POLE_SIDES, "PoleCollar",
    )
    common.add_lathe(
        builder, [(SHAFT_RADIUS, COLLAR_TOP), (SHAFT_RADIUS, POLE_HEIGHT), (0.0, POLE_HEIGHT)], POLE_SIDES, colour_material,
    )
    return common.finish_object("Shaft", builder, collection, origin=(0.0, 0.0, HINGE_TOP))


def build_pole(scene, collection_name, colour_material):
    collection = common.create_collection(scene, collection_name)
    build_fixed_part(collection)
    build_shaft(collection, colour_material)
    common.add_empty("GrappleAnchor", (0.0, 0.0, GRAPPLE_ANCHOR_HEIGHT), collection)
    return collection


def append_collection(blend_path, collection_name):
    with bpy.data.libraries.load(str(blend_path), link=False) as (source, target):
        target.collections = [collection_name]
    return target.collections[0]


def recoloured_player_material(hex_colour):
    material = bpy.data.materials["PlayerColour"].copy()
    material.node_tree.nodes["PlayerColour"].outputs[0].default_value = common.linear_colour_from_hex(hex_colour)
    return material


def render_previews(scene, red_collection, blue_collection):
    for scene_object in list(red_collection.objects) + list(blue_collection.objects):
        scene_object.hide_render = True
    camera = common.build_preview_stage(scene, width=1600, height=1000)
    shot_collection = common.create_collection(scene, "PolesShot")
    player_collection = append_collection(common.MODELS_DIRECTORY / "player" / "Player.blend", "Player")
    for scene_object in player_collection.objects:
        scene_object.hide_render = True
    red_player_material = recoloured_player_material(PLAYER_RED)

    red_player_copies = common.place_copies(
        list(player_collection.objects), shot_collection, Vector((-2.1, 0.0, 0.0)), common.PLAYER_IMPORT_SCALE,
    )
    for player_copy in red_player_copies:
        player_copy.data = player_copy.data.copy()
        for slot_index, slot_material in enumerate(player_copy.data.materials):
            if slot_material.name.split(".")[0] == "PlayerColour":
                player_copy.data.materials[slot_index] = red_player_material
    common.place_copies(list(red_collection.objects), shot_collection, Vector((-0.7, 0.0, 0.0)))
    common.place_copies(list(blue_collection.objects), shot_collection, Vector((0.7, 0.0, 0.0)))
    common.place_copies(
        list(player_collection.objects), shot_collection, Vector((2.1, 0.0, 0.0)), common.PLAYER_IMPORT_SCALE,
    )

    target = Vector((0.0, 0.0, 1.1))
    common.render_shot(scene, camera, common.GROUP_DIRECTORY / "preview-slalom-poles-front.png", target, 10.0, 10.0, 12.5)
    common.render_shot(scene, camera, common.GROUP_DIRECTORY / "preview-slalom-poles-game.png", target, 0.0, 50.0, 12.5)

    camera.data.sensor_fit = "VERTICAL"
    camera.data.angle_y = math.radians(60.0)
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    focus = Vector((0.0, 0.0, 1.35))
    for game_distance in (13, 17):
        common.render_shot(
            scene, camera, common.GROUP_DIRECTORY / f"preview-slalom-poles-game-camera-{game_distance}.png",
            focus, 0.0, 51.0, float(game_distance),
        )


def main():
    scene = common.start_scene()
    common.MATERIAL_SPECIFICATIONS["PoleRed"] = ("#E5261F", 0.3, common.PLAIN)
    common.MATERIAL_SPECIFICATIONS["PoleBlue"] = ("#1F6FD0", 0.3, common.PLAIN)
    common.MATERIAL_SPECIFICATIONS["PoleCollar"] = ("#F08A2C", 0.4, common.PLAIN)
    red_collection = build_pole(scene, "SlalomPoleRed", "PoleRed")
    bpy.context.view_layer.update()
    common.print_statistics(red_collection)
    common.export_collection_as_fbx(scene, red_collection, common.GROUP_DIRECTORY / "SlalomPoleRed.fbx")
    red_names = {scene_object: scene_object.name for scene_object in red_collection.objects}
    for scene_object in red_collection.objects:
        scene_object.name = f"Red{scene_object.name}"

    blue_collection = build_pole(scene, "SlalomPoleBlue", "PoleBlue")
    bpy.context.view_layer.update()
    common.print_statistics(blue_collection)
    common.export_collection_as_fbx(scene, blue_collection, common.GROUP_DIRECTORY / "SlalomPoleBlue.fbx")
    for scene_object in blue_collection.objects:
        scene_object.name = f"Blue{scene_object.name}"
    for scene_object, original_name in red_names.items():
        scene_object.name = original_name

    common.save_blend(common.GROUP_DIRECTORY / "SlalomPoles.blend")
    render_previews(scene, red_collection, blue_collection)


main()

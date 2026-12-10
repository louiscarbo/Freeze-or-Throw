import math
import pathlib
import random
import sys

from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

POST_HEIGHT = 2.0
POST_RADIUS = 0.1
BOARD_THICKNESS = 0.06
BOARD_HALF_HEIGHT = 0.14

ARROW_OUTLINE = [
    (-0.34, -BOARD_HALF_HEIGHT),
    (0.3, -BOARD_HALF_HEIGHT),
    (0.52, 0.0),
    (0.3, BOARD_HALF_HEIGHT),
    (-0.34, BOARD_HALF_HEIGHT),
    (-0.27, 0.0),
]

BOARDS = [
    {"height": 1.6, "heading_degrees": 196.0, "roll_degrees": 4.0, "material": "PropWood", "seed": 3},
    {"height": 1.2, "heading_degrees": -22.0, "roll_degrees": -5.0, "material": "PropWood", "seed": 4},
]


def build_signpost(scene):
    random_source = random.Random(71)
    collection = common.create_collection(scene, "Signpost")
    builder = common.MeshBuilder(seed=71)
    snow_builder = common.MeshBuilder(seed=72)

    post_top = Vector((0.035, 0.02, POST_HEIGHT))
    common.add_sweep(
        builder,
        [Vector((0.0, 0.0, -0.05)), Vector((0.02, 0.01, POST_HEIGHT * 0.5)), post_top - Vector((0.0, 0.0, 0.06)), post_top],
        common.round_profile(POST_RADIUS, 7, 12.0), "PropWoodDark", scales=[1.1, 1.0, 0.95, 0.75],
    )

    for board in BOARDS:
        heading = math.radians(board["heading_degrees"])
        roll = math.radians(board["roll_degrees"])
        level_direction = Vector((math.cos(heading), math.sin(heading), 0.0))
        along_direction = (level_direction * math.cos(roll) + Vector((0.0, 0.0, 1.0)) * math.sin(roll)).normalized()
        up_direction = (Vector((0.0, 0.0, 1.0)) * math.cos(roll) - level_direction * math.sin(roll)).normalized()
        normal_direction = along_direction.cross(up_direction).normalized()
        if normal_direction.y > 0.0:
            normal_direction = -normal_direction
        post_centre = Vector((0.02, 0.01, board["height"]))
        origin = post_centre + normal_direction * (POST_RADIUS + BOARD_THICKNESS / 2 - 0.015) + along_direction * 0.12
        common.add_prism(builder, ARROW_OUTLINE, BOARD_THICKNESS, board["material"], origin, along_direction, up_direction)
        for nail_along in (-0.2, -0.04):
            nail_position = origin + along_direction * (nail_along - 0.0) + normal_direction * (BOARD_THICKNESS / 2 + 0.005)
            common.add_box(builder, nail_position, (0.035, 0.035, 0.035), "Charcoal")
        snow_centre = origin + along_direction * 0.02 + up_direction * (BOARD_HALF_HEIGHT + 0.012)
        common.add_blob(
            snow_builder, snow_centre, (0.3, 0.055, 0.04), "Snow", seed=board["seed"], subdivisions=1,
            tangent_jitter=0.2, radial_jitter=0.15, floor_height=None,
            orientation=common.rotation_about_z(board["heading_degrees"]),
        )
    builder.to_object("Signpost", collection)

    common.add_blob(
        snow_builder, post_top + Vector((0.0, 0.0, 0.02)), (0.125, 0.12, 0.085), "Snow", seed=9, subdivisions=1,
        tangent_jitter=0.12, radial_jitter=0.1, floor_height=post_top.z - 0.015,
    )
    for centre, radii, seed in (
        ((0.02, 0.02, 0.03), (0.42, 0.38, 0.17), 15),
        ((0.26, -0.14, 0.02), (0.22, 0.2, 0.1), 16),
    ):
        common.add_blob(
            snow_builder, centre, radii, "Snow", seed=seed, subdivisions=2 if radii[0] > 0.3 else 1,
            tangent_jitter=0.14, radial_jitter=0.12, floor_height=0.0,
        )
    snow_builder.to_object("SnowCap", collection)
    return collection


def build_all(scene):
    return {"Signpost": build_signpost(scene)}


def main():
    scene = common.start_scene()
    collections = build_all(scene)
    for name, collection in collections.items():
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, OUTPUT_DIRECTORY / f"{name}.fbx")
    common.save_blend(OUTPUT_DIRECTORY / "Signpost.blend")
    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY)
    stage.render_model(
        "Signpost", collections["Signpost"], list(collections.values()), front_azimuth=14.0, front_elevation=10.0
    )


if __name__ == "__main__":
    main()

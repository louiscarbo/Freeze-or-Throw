import pathlib
import random
import sys

from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

RUNNER_OFFSET = 0.24
RUNNER_SIZE = 0.075
DECK_HEIGHT = 0.34
SLAT_COUNT = 5
SLAT_WIDTH = 0.098
SLAT_PITCH = 0.116
SLAT_THICKNESS = 0.04
ROPE_RADIUS = 0.032


def build_sled(scene):
    random_source = random.Random(51)
    collection = common.create_collection(scene, "Sled")
    builder = common.MeshBuilder(seed=51)
    half_runner = RUNNER_SIZE / 2

    for side_sign in (-1, 1):
        across = side_sign * RUNNER_OFFSET
        runner_path = [
            Vector((across, 0.64, half_runner)),
            Vector((across, -0.3, half_runner)),
            Vector((across, -0.5, half_runner + 0.03)),
            Vector((across, -0.62, half_runner + 0.11)),
            Vector((across, -0.68, half_runner + 0.22)),
            Vector((across, -0.66, DECK_HEIGHT - 0.01)),
        ]
        common.add_sweep(
            builder, runner_path, common.rectangle_profile(RUNNER_SIZE, RUNNER_SIZE), "PropWoodDark",
            up_reference=(1.0, 0.0, 0.0),
        )
        for along in (-0.32, 0.12, 0.52):
            common.add_box(
                builder, (across, along, (RUNNER_SIZE + DECK_HEIGHT - SLAT_THICKNESS) / 2),
                (0.06, 0.065, DECK_HEIGHT - SLAT_THICKNESS - RUNNER_SIZE + 0.02), "PropWoodDark", jitter=0.003,
            )

    for along in (-0.32, 0.12, 0.52):
        common.add_box(
            builder, (0.0, along, DECK_HEIGHT - SLAT_THICKNESS - 0.025),
            (RUNNER_OFFSET * 2 + 0.1, 0.075, 0.05), "PropWoodDark", jitter=0.003,
        )
    common.add_box(
        builder, (0.0, -0.665, DECK_HEIGHT - 0.03), (RUNNER_OFFSET * 2 + 0.12, 0.07, 0.07), "PropWoodDark",
        jitter=0.003,
    )

    for slat_index in range(SLAT_COUNT):
        across = (slat_index - (SLAT_COUNT - 1) / 2) * SLAT_PITCH
        is_outer = slat_index in (0, SLAT_COUNT - 1)
        slat_length = 1.06 if is_outer else 1.14
        common.add_box(
            builder,
            (across, 0.08 + random_source.uniform(-0.012, 0.012), DECK_HEIGHT - SLAT_THICKNESS / 2),
            (SLAT_WIDTH, slat_length, SLAT_THICKNESS), "PropWood", jitter=0.004,
        )

    rope_path = [
        Vector((-0.2, -0.7, DECK_HEIGHT - 0.03)),
        Vector((-0.23, -0.8, 0.18)),
        Vector((-0.22, -0.92, 0.06)),
        Vector((-0.17, -1.04, ROPE_RADIUS)),
        Vector((-0.06, -1.14, ROPE_RADIUS)),
        Vector((0.08, -1.16, ROPE_RADIUS)),
        Vector((0.19, -1.08, ROPE_RADIUS)),
        Vector((0.24, -0.95, 0.05)),
        Vector((0.24, -0.82, 0.16)),
        Vector((0.2, -0.7, DECK_HEIGHT - 0.03)),
    ]
    common.add_sweep(builder, rope_path, common.round_profile(ROPE_RADIUS, 5), "Rope")
    builder.to_object("Sled", collection)

    snow_builder = common.MeshBuilder(seed=52)
    for centre, radii in (
        ((0.08, 0.36, DECK_HEIGHT + 0.015), (0.2, 0.26, 0.06)),
        ((-0.1, 0.16, DECK_HEIGHT + 0.012), (0.13, 0.15, 0.045)),
    ):
        common.add_blob(
            snow_builder, centre, radii, "Snow", seed=random_source.randrange(10000), subdivisions=1,
            tangent_jitter=0.28, radial_jitter=0.2, floor_height=DECK_HEIGHT + 0.003,
            orientation=common.rotation_about_z(random_source.uniform(0.0, 180.0)),
        )
    snow_builder.to_object("SnowCap", collection)
    return collection


def build_all(scene):
    return {"Sled": build_sled(scene)}


def main():
    scene = common.start_scene()
    collections = build_all(scene)
    for name, collection in collections.items():
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, OUTPUT_DIRECTORY / f"{name}.fbx")
    common.save_blend(OUTPUT_DIRECTORY / "Sled.blend")
    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY)
    stage.render_model("Sled", collections["Sled"], list(collections.values()), front_azimuth=38.0, front_elevation=20.0)


if __name__ == "__main__":
    main()

import math
import pathlib
import random
import sys

from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

SKI_LENGTH = 1.72
SKI_WIDTH = 0.16
SKI_THICKNESS = 0.045
POLE_LENGTH = 1.38
POLE_RADIUS = 0.03


def add_ski(builder, base, lean_degrees, back_lean_degrees):
    lean = math.radians(lean_degrees)
    back_lean = math.radians(back_lean_degrees)
    direction = Vector((math.sin(lean), math.sin(back_lean), math.cos(lean) * math.cos(back_lean))).normalized()
    forward = Vector((0.0, -1.0, 0.0))
    base = Vector(base)

    def station(distance, forward_bend):
        return base + direction * distance + forward * forward_bend

    profile = common.rectangle_profile(SKI_WIDTH, SKI_THICKNESS)
    common.add_sweep(
        builder, [station(-0.1, 0.0), station(0.62, 0.0)], profile, "PropWood", up_reference=(0.0, 1.0, 0.0),
        scales=[(0.9, 1.0), (0.94, 1.0)],
    )
    common.add_sweep(
        builder, [station(0.62, 0.0), station(0.86, 0.0)],
        common.rectangle_profile(SKI_WIDTH * 0.7, SKI_THICKNESS * 2.4), "Charcoal", up_reference=(0.0, 1.0, 0.0),
    )
    common.add_sweep(
        builder, [station(0.86, 0.0), station(1.22, 0.0)], profile, "PropWood", up_reference=(0.0, 1.0, 0.0),
        scales=[(0.94, 1.0), (1.0, 1.0)],
    )
    common.add_sweep(
        builder,
        [station(1.22, 0.0), station(1.42, 0.0), station(1.54, 0.03), station(SKI_LENGTH - 0.1, 0.085)],
        profile, "Carrot", up_reference=(0.0, 1.0, 0.0),
        scales=[(1.0, 1.0), (1.0, 1.0), (0.92, 1.0), (0.62, 1.0)],
    )


def add_pole(builder, base, lean_degrees, back_lean_degrees):
    lean = math.radians(lean_degrees)
    back_lean = math.radians(back_lean_degrees)
    direction = Vector((math.sin(lean), math.sin(back_lean), math.cos(lean) * math.cos(back_lean))).normalized()
    base = Vector(base)
    common.add_sweep(
        builder, [base - direction * 0.08, base + direction * (POLE_LENGTH - 0.2)],
        common.round_profile(POLE_RADIUS, 6), "Metal",
    )
    common.add_sweep(
        builder,
        [base + direction * (POLE_LENGTH - 0.2), base + direction * (POLE_LENGTH - 0.02), base + direction * POLE_LENGTH],
        common.round_profile(POLE_RADIUS * 1.55, 6), "Charcoal", scales=[1.0, 1.1, 0.8],
    )
    common.add_sweep(
        builder, [base + direction * 0.2, base + direction * 0.235],
        common.round_profile(0.105, 7), "Carrot",
    )


def build_skis(scene):
    random_source = random.Random(61)
    collection = common.create_collection(scene, "Skis")
    builder = common.MeshBuilder(seed=61)
    add_ski(builder, (-0.11, 0.02, 0.12), -9.0, 4.0)
    add_ski(builder, (0.11, 0.08, 0.12), 8.0, 7.0)
    add_pole(builder, (-0.4, -0.1, 0.1), -15.0, 3.0)
    add_pole(builder, (0.42, -0.06, 0.1), 16.0, 6.0)
    builder.to_object("Skis", collection)

    snow_builder = common.MeshBuilder(seed=62)
    for centre, radii in (
        ((0.0, 0.03, 0.06), (0.62, 0.46, 0.26)),
        ((0.34, -0.16, 0.03), (0.3, 0.26, 0.15)),
        ((-0.38, 0.12, 0.03), (0.26, 0.24, 0.13)),
    ):
        common.add_blob(
            snow_builder, centre, radii, "Snow", seed=random_source.randrange(10000), subdivisions=2,
            tangent_jitter=0.14, radial_jitter=0.12, floor_height=0.0,
        )
    snow_builder.to_object("SnowMound", collection)
    return collection


def build_all(scene):
    return {"Skis": build_skis(scene)}


def main():
    scene = common.start_scene()
    collections = build_all(scene)
    for name, collection in collections.items():
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, OUTPUT_DIRECTORY / f"{name}.fbx")
    common.save_blend(OUTPUT_DIRECTORY / "Skis.blend")
    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY)
    stage.render_model("Skis", collections["Skis"], list(collections.values()), front_azimuth=22.0, front_elevation=12.0)


if __name__ == "__main__":
    main()

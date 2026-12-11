import math
import pathlib
import random
import sys

from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

JETTY_LENGTH = 4.5
JETTY_WIDTH = 1.5
DECK_HEIGHT = 0.35
PLANK_THICKNESS = 0.07
PLANK_PITCH = 0.36
PLANK_GAP = 0.06
FLAT_PLANK_COUNT = 10
RAMP_END_HEIGHT = 0.06
POST_RADIUS = 0.1
POST_DEPTH = 1.1
SHORE_LINE = 1.3


def add_post(builder, random_source, position, top_height, radius, side_count=7):
    lean = Vector((random_source.uniform(-0.03, 0.03), random_source.uniform(-0.03, 0.03), 0.0))
    path = [
        Vector((position[0], position[1], -POST_DEPTH)) - lean,
        Vector((position[0], position[1], top_height - 0.05)) + lean,
        Vector((position[0], position[1], top_height)) + lean,
    ]
    common.add_sweep(
        builder, path, common.round_profile(radius, side_count, random_source.uniform(0.0, 50.0)),
        "PropWoodDark", scales=[1.08, 1.0, 0.8],
    )
    return path[-1]


def add_rope_coil(builder, centre, post_radius, start_height, turn_count, rope_radius):
    points_per_turn = 8
    coil_radius = post_radius + rope_radius * 0.9
    path = []
    for point_index in range(turn_count * points_per_turn + 1):
        angle = math.tau * point_index / points_per_turn
        path.append(Vector((
            centre.x + math.cos(angle) * coil_radius,
            centre.y + math.sin(angle) * coil_radius,
            start_height + rope_radius * 1.9 * point_index / points_per_turn,
        )))
    last_point = path[-1]
    path.append(last_point + Vector((0.1, 0.06, -0.02)))
    path.append(last_point + Vector((0.16, 0.2, -0.16)))
    common.add_sweep(builder, path, common.round_profile(rope_radius, 4), "Rope")

    loose_path = [
        Vector((centre.x - coil_radius, centre.y + 0.02, start_height + rope_radius)),
        Vector((centre.x - coil_radius - 0.12, centre.y + 0.1, DECK_HEIGHT + rope_radius * 0.9)),
        Vector((centre.x - coil_radius - 0.38, centre.y + 0.2, DECK_HEIGHT + rope_radius * 0.9)),
        Vector((centre.x - coil_radius - 0.55, centre.y + 0.48, DECK_HEIGHT + rope_radius * 0.9)),
        Vector((centre.x - coil_radius - 0.42, centre.y + 0.74, DECK_HEIGHT + rope_radius * 0.9)),
    ]
    common.add_sweep(builder, loose_path, common.round_profile(rope_radius, 4), "Rope")


def build_jetty(scene):
    random_source = random.Random(77)
    collection = common.create_collection(scene, "Jetty")
    builder = common.MeshBuilder(seed=77)
    snow_builder = common.MeshBuilder(seed=78)

    sea_end = -JETTY_LENGTH / 2
    flat_end = sea_end + FLAT_PLANK_COUNT * PLANK_PITCH
    ramp_length = JETTY_LENGTH / 2 - flat_end
    ramp_drop = DECK_HEIGHT - RAMP_END_HEIGHT
    ramp_pitch_degrees = math.degrees(math.atan2(ramp_drop, ramp_length))
    plank_centre_height = DECK_HEIGHT - PLANK_THICKNESS / 2

    plank_tops = []
    for plank_index in range(FLAT_PLANK_COUNT):
        plank_length = JETTY_WIDTH + random_source.uniform(-0.07, 0.07)
        centre = Vector((
            random_source.uniform(-0.035, 0.035),
            sea_end + (plank_index + 0.5) * PLANK_PITCH,
            plank_centre_height + random_source.uniform(-0.008, 0.008),
        ))
        common.add_box(
            builder, centre, (plank_length, PLANK_PITCH - PLANK_GAP, PLANK_THICKNESS),
            "PropWood" if plank_index % 4 != 2 else "PropWoodDark",
            orientation=common.rotation_about_z(random_source.uniform(-1.6, 1.6)),
            jitter=0.006,
        )
        plank_tops.append(centre + Vector((0.0, 0.0, PLANK_THICKNESS / 2)))

    ramp_plank_count = 3
    ramp_plank_pitch = math.hypot(ramp_length, ramp_drop) / ramp_plank_count
    ramp_orientation = common.rotation_from_euler_degrees(-ramp_pitch_degrees, 0.0, 0.0)
    for plank_index in range(ramp_plank_count):
        fraction = (plank_index + 0.5) / ramp_plank_count
        centre = Vector((
            random_source.uniform(-0.03, 0.03),
            flat_end + ramp_length * fraction,
            DECK_HEIGHT - ramp_drop * fraction - PLANK_THICKNESS / 2,
        ))
        common.add_box(
            builder, centre,
            (JETTY_WIDTH + random_source.uniform(-0.06, 0.06), ramp_plank_pitch - PLANK_GAP, PLANK_THICKNESS),
            "PropWood", orientation=ramp_orientation, jitter=0.006,
        )

    stringer_height = 0.14
    for side_sign in (-1, 1):
        common.add_box(
            builder,
            (side_sign * 0.5, (sea_end + 0.06 + flat_end) / 2, DECK_HEIGHT - PLANK_THICKNESS - stringer_height / 2),
            (0.13, flat_end - sea_end - 0.12, stringer_height),
            "PropWoodDark", jitter=0.005,
        )
        common.add_box(
            builder,
            (side_sign * 0.5, flat_end + ramp_length / 2,
             DECK_HEIGHT - ramp_drop / 2 - PLANK_THICKNESS - stringer_height / 2 + 0.01),
            (0.13, math.hypot(ramp_length, ramp_drop), stringer_height),
            "PropWoodDark", orientation=ramp_orientation, jitter=0.005,
        )

    post_offset = JETTY_WIDTH / 2 + POST_RADIUS * 0.75
    post_tops = []
    mooring_position = None
    for row_index, row_position in enumerate((sea_end + 0.3, sea_end + 1.85, flat_end - 0.2)):
        for side_sign in (-1, 1):
            is_mooring_post = row_index == 0 and side_sign == 1
            top_height = 1.02 if is_mooring_post else DECK_HEIGHT + random_source.uniform(0.2, 0.32)
            radius = POST_RADIUS * (1.25 if is_mooring_post else 1.0)
            top_point = add_post(builder, random_source, (side_sign * post_offset, row_position), top_height, radius)
            post_tops.append((top_point, radius))
            if is_mooring_post:
                mooring_position = Vector((side_sign * post_offset, row_position, 0.0))

    add_rope_coil(builder, mooring_position, POST_RADIUS * 1.25, DECK_HEIGHT + 0.14, 3, 0.042)

    for top_point, radius in post_tops:
        common.add_blob(
            snow_builder, top_point + Vector((0.0, 0.0, 0.015)), (radius * 1.05, radius * 1.05, radius * 0.55), "Snow",
            seed=random_source.randrange(10000), subdivisions=1, tangent_jitter=0.1, radial_jitter=0.1,
            floor_height=top_point.z - 0.01,
        )
    for plank_index, across, drift_blobs in (
        (1, -0.36, ((0.0, 0.0, 0.3, 0.2), (0.22, 0.14, 0.2, 0.16))),
        (4, 0.3, ((0.0, 0.0, 0.34, 0.24), (-0.24, -0.12, 0.2, 0.15), (0.12, 0.2, 0.16, 0.13))),
        (7, -0.28, ((0.0, 0.0, 0.3, 0.26), (0.26, -0.1, 0.22, 0.15))),
    ):
        top = plank_tops[plank_index]
        for blob_across, blob_along, radius_across, radius_along in drift_blobs:
            common.add_blob(
                snow_builder, (across + blob_across, top.y + blob_along, DECK_HEIGHT + 0.02),
                (radius_across, radius_along, random_source.uniform(0.06, 0.09)), "Snow",
                seed=random_source.randrange(10000), subdivisions=1, tangent_jitter=0.3, radial_jitter=0.22,
                floor_height=DECK_HEIGHT + 0.004,
                orientation=common.rotation_about_z(random_source.uniform(0.0, 180.0)),
            )

    builder.to_object("Jetty", collection)
    snow_builder.to_object("SnowCap", collection)
    return collection


def build_all(scene):
    return {"Jetty": build_jetty(scene)}


def main():
    scene = common.start_scene()
    collections = build_all(scene)
    for name, collection in collections.items():
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, OUTPUT_DIRECTORY / f"{name}.fbx")
    common.save_blend(OUTPUT_DIRECTORY / "Jetty.blend")
    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY, stage_scale=2.0)
    stage.render_model(
        "Jetty", collections["Jetty"], list(collections.values()), ground="shore", shore_line=SHORE_LINE,
        front_azimuth=38.0, front_elevation=18.0, margin=1.05,
    )


if __name__ == "__main__":
    main()

import math
import pathlib
import random
import sys

from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import landmarks_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

HOLE_CENTRE = Vector((-0.42, -0.05, 0.0))
HOLE_SEGMENTS = 10
HOLE_WATER_RADIUS = 0.36
STOOL_CENTRE = Vector((0.7, 0.3, 0.0))
STOOL_SEAT_HEIGHT = 0.48
BUCKET_CENTRE = Vector((0.4, -0.62, 0.0))
BUCKET_HEIGHT = 0.39
BUCKET_BOTTOM_RADIUS = 0.195
BUCKET_TOP_RADIUS = 0.25
BUCKET_SIDE_COUNT = 8
ROD_BUTT = Vector((0.42, 0.14, 0.035))
ROD_FORK = Vector((0.02, 0.03, 0.52))
ROD_REACH = 2.05


def jittered_ring(centre, radius, height, random_source, jitter):
    ring = []
    for segment_index in range(HOLE_SEGMENTS):
        angle = 2 * math.pi * segment_index / HOLE_SEGMENTS
        reach = radius * (1 + random_source.uniform(-jitter, jitter))
        ring.append(centre + Vector((math.cos(angle) * reach, math.sin(angle) * reach, height)))
    return ring


def build_hole(collection, random_source):
    builder = common.MeshBuilder()
    water_ring = jittered_ring(HOLE_CENTRE, HOLE_WATER_RADIUS, 0.02, random_source, 0.07)
    lip_ring = jittered_ring(HOLE_CENTRE, HOLE_WATER_RADIUS + 0.05, 0.1, random_source, 0.05)
    crest_ring = jittered_ring(HOLE_CENTRE, HOLE_WATER_RADIUS + 0.15, 0.125, random_source, 0.06)
    foot_ring = jittered_ring(HOLE_CENTRE, HOLE_WATER_RADIUS + 0.36, 0.0, random_source, 0.12)
    above_hole = HOLE_CENTRE + Vector((0.0, 0.0, 0.6))
    below_hole = HOLE_CENTRE + Vector((0.0, 0.0, -2.0))
    builder.add_face(water_ring, "WaterDark", away_from=below_hole)
    for segment_index in range(HOLE_SEGMENTS):
        next_index = (segment_index + 1) % HOLE_SEGMENTS
        builder.add_face(
            [water_ring[segment_index], water_ring[next_index], lip_ring[next_index], lip_ring[segment_index]],
            "IceDeep",
            toward=above_hole,
        )
        builder.add_face(
            [lip_ring[segment_index], lip_ring[next_index], crest_ring[next_index], crest_ring[segment_index]],
            "Snow",
            away_from=below_hole,
        )
        builder.add_face(
            [crest_ring[segment_index], crest_ring[next_index], foot_ring[next_index], foot_ring[segment_index]],
            "Snow",
            away_from=below_hole,
        )

    for chunk_offset, chunk_size, chunk_turn_degrees in (
        (Vector((-0.5, 0.42, 0.0)), (0.27, 0.2, 0.15), 25.0),
        (Vector((-0.22, 0.6, 0.0)), (0.2, 0.16, 0.11), -35.0),
    ):
        turn = math.radians(chunk_turn_degrees)
        chunk_centre = HOLE_CENTRE + chunk_offset
        bottom_corners = []
        top_corners = []
        for corner_x, corner_y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            local_x = corner_x * chunk_size[0] / 2 * (1 + random_source.uniform(-0.15, 0.15))
            local_y = corner_y * chunk_size[1] / 2 * (1 + random_source.uniform(-0.15, 0.15))
            turned = Vector((
                local_x * math.cos(turn) - local_y * math.sin(turn),
                local_x * math.sin(turn) + local_y * math.cos(turn),
                0.0,
            ))
            bottom_corners.append(chunk_centre + turned)
            top_corners.append(chunk_centre + turned * 0.86 + Vector((0.0, 0.0, chunk_size[2] * (1 + random_source.uniform(-0.2, 0.2)))))
        builder.add_hexahedron(bottom_corners, top_corners, "IceDeep", top_material_name="Ice", include_bottom=False)
    return builder.create_object("Hole", collection, origin=HOLE_CENTRE)


def build_stool(collection, random_source):
    builder = common.MeshBuilder()
    seat_rings = common.lathe_rings(
        STOOL_CENTRE,
        [(0.26, STOOL_SEAT_HEIGHT), (0.28, STOOL_SEAT_HEIGHT + 0.07)],
        8,
        random_source=random_source,
        radius_jitter=0.03,
        phase_degrees=22.5,
    )
    builder.add_rings(seat_rings, "PropWood", start_cap_material_name="PropWoodDark", end_cap_material_name="PropWood",
                      texture_around=True)
    cushion_rings = common.lathe_rings(
        STOOL_CENTRE,
        [(0.26, STOOL_SEAT_HEIGHT + 0.07), (0.275, STOOL_SEAT_HEIGHT + 0.11), (0.215, STOOL_SEAT_HEIGHT + 0.155)],
        8,
        phase_degrees=22.5,
    )
    builder.add_rings(cushion_rings, "KnitNeutral", end_cap_material_name="KnitNeutral", texture_around=True)
    for leg_index in range(3):
        angle = math.radians(90.0 + 120.0 * leg_index)
        outward = Vector((math.cos(angle), math.sin(angle), 0.0))
        builder.add_stick(
            STOOL_CENTRE + outward * 0.28 + Vector((0.0, 0.0, 0.02)),
            STOOL_CENTRE + outward * 0.13 + Vector((0.0, 0.0, STOOL_SEAT_HEIGHT + 0.01)),
            0.034,
            0.042,
            4,
            "PropWoodDark",
            phase_degrees=45.0,
        )
    return builder.create_object("Stool", collection, origin=STOOL_CENTRE)


def build_rod(collection, random_source):
    builder = common.MeshBuilder()
    rod_direction = (ROD_FORK - ROD_BUTT)
    rod_tip = ROD_BUTT + rod_direction * ROD_REACH
    builder.add_stick(ROD_BUTT, rod_tip, 0.03, 0.013, 5, "PropWood")
    builder.add_stick(ROD_BUTT + rod_direction * 0.03, ROD_BUTT + rod_direction * 0.36, 0.043, 0.039, 5, "Rope")

    horizontal_rod_direction = Vector((rod_direction.x, rod_direction.y, 0.0)).normalized()
    fork_sideways = Vector((-horizontal_rod_direction.y, horizontal_rod_direction.x, 0.0))
    post_top = Vector((ROD_FORK.x, ROD_FORK.y, ROD_FORK.z - 0.09))
    post_foot = Vector((ROD_FORK.x + 0.015, ROD_FORK.y + 0.01, 0.0))
    builder.add_stick(post_foot, post_top, 0.042, 0.034, 5, "PropWoodDark", cap_material_name="PropWood")
    for side_sign in (-1.0, 1.0):
        builder.add_stick(
            post_top - Vector((0.0, 0.0, 0.02)),
            post_top + fork_sideways * side_sign * 0.1 + Vector((0.0, 0.0, 0.19)),
            0.03,
            0.022,
            4,
            "PropWoodDark",
            cap_material_name="PropWood",
        )
    builder.add_mound(post_foot, (0.2, 0.18), 0.11, "Snow", random_source)

    bobber_position = HOLE_CENTRE + Vector((0.03, -0.02, 0.082))
    builder.add_stick(rod_tip, bobber_position + Vector((0.0, 0.0, 0.03)), 0.009, 0.009, 3, "Charcoal")
    builder.add_blob(bobber_position, (0.06, 0.06, 0.062), "Carrot", random_source, jitter=0.0)
    builder.add_stick(bobber_position + Vector((0.0, 0.0, 0.045)), bobber_position + Vector((0.0, 0.0, 0.105)),
                      0.018, 0.012, 4, "Snow")
    return builder.create_object("Rod", collection, origin=post_foot)


def add_fish(builder, nose, direction, length, tall_axis):
    forward = Vector(direction).normalized()
    tall = (Vector(tall_axis) - forward * Vector(tall_axis).dot(forward)).normalized()
    thin = forward.cross(tall).normalized()
    stations = [(0.14, 0.09), (0.4, 0.135), (0.68, 0.095), (0.86, 0.035)]
    rings = []
    for station_fraction, half_height_fraction in stations:
        ring_centre = Vector(nose) + forward * length * station_fraction
        half_height = length * half_height_fraction
        rings.append(common.circle_points(ring_centre, tall, thin, half_height, half_height * 0.55, 5, phase_degrees=90.0))
    builder.add_rings(rings, "Metal", start_point=Vector(nose), end_point=Vector(nose) + forward * length * 0.9)
    tail_root = Vector(nose) + forward * length * 0.84
    tail_end = Vector(nose) + forward * length * 1.08
    for side_sign in (-1.0, 1.0):
        side_offset = thin * side_sign * 0.004
        builder.add_face(
            [
                tail_root + side_offset,
                tail_end + tall * length * 0.17 + side_offset,
                tail_end - tall * length * 0.17 + side_offset,
            ],
            "IceDeep",
            away_from=tail_root - side_offset * 50,
        )
    eye_centre = Vector(nose) + forward * length * 0.17 + tall * length * 0.025
    for side_sign in (-1.0, 1.0):
        eye_position = eye_centre + thin * side_sign * length * 0.052
        eye_size = length * 0.028
        builder.add_face(
            [
                eye_position + forward * eye_size,
                eye_position + tall * eye_size,
                eye_position - forward * eye_size,
                eye_position - tall * eye_size,
            ],
            "Charcoal",
            away_from=eye_centre,
        )


def build_bucket(collection, random_source):
    builder = common.MeshBuilder()
    outer_rings = common.lathe_rings(
        BUCKET_CENTRE,
        [(BUCKET_BOTTOM_RADIUS, 0.0), (BUCKET_TOP_RADIUS, BUCKET_HEIGHT)],
        BUCKET_SIDE_COUNT,
        phase_degrees=22.5,
    )
    builder.add_rings(outer_rings, "PropWood")
    rim_inner_radius = BUCKET_TOP_RADIUS - 0.04
    contents_height = BUCKET_HEIGHT - 0.1
    rim_inner_ring = common.lathe_rings(BUCKET_CENTRE, [(rim_inner_radius, BUCKET_HEIGHT)], BUCKET_SIDE_COUNT, phase_degrees=22.5)[0]
    contents_ring = common.lathe_rings(BUCKET_CENTRE, [(rim_inner_radius - 0.008, contents_height)], BUCKET_SIDE_COUNT, phase_degrees=22.5)[0]
    below_bucket = BUCKET_CENTRE + Vector((0.0, 0.0, -2.0))
    bucket_axis_point = BUCKET_CENTRE + Vector((0.0, 0.0, BUCKET_HEIGHT))
    top_ring = outer_rings[1]
    for side_index in range(BUCKET_SIDE_COUNT):
        next_index = (side_index + 1) % BUCKET_SIDE_COUNT
        builder.add_face(
            [top_ring[side_index], top_ring[next_index], rim_inner_ring[next_index], rim_inner_ring[side_index]],
            "PropWoodDark",
            away_from=below_bucket,
            texture_along=top_ring[next_index] - top_ring[side_index],
        )
        builder.add_face(
            [rim_inner_ring[side_index], rim_inner_ring[next_index], contents_ring[next_index], contents_ring[side_index]],
            "PropWoodDark",
            toward=bucket_axis_point,
        )
    builder.add_face(contents_ring, "Ice", away_from=below_bucket)

    for hoop_height in (0.07, 0.26):
        hoop_profile = []
        for height in (hoop_height, hoop_height + 0.045):
            radius = BUCKET_BOTTOM_RADIUS + (BUCKET_TOP_RADIUS - BUCKET_BOTTOM_RADIUS) * height / BUCKET_HEIGHT
            hoop_profile.append((radius + 0.012, height))
        hoop_rings = common.lathe_rings(BUCKET_CENTRE, hoop_profile, BUCKET_SIDE_COUNT, phase_degrees=22.5)
        builder.add_rings(hoop_rings, "Metal", start_cap_material_name="Metal", end_cap_material_name="Metal")

    handle_points = []
    handle_segment_count = 6
    handle_tilt = math.radians(52.0)
    for point_index in range(handle_segment_count + 1):
        sweep = math.pi * point_index / handle_segment_count
        lift = math.sin(sweep) * 0.27
        handle_points.append(BUCKET_CENTRE + Vector((
            math.cos(sweep) * (BUCKET_TOP_RADIUS + 0.004),
            lift * math.sin(handle_tilt),
            BUCKET_HEIGHT - 0.02 + lift * math.cos(handle_tilt),
        )))
    for segment_start, segment_end in zip(handle_points, handle_points[1:]):
        builder.add_stick(segment_start, segment_end, 0.014, 0.014, 3, "Rope")

    add_fish(builder, BUCKET_CENTRE + Vector((-0.05, -0.03, contents_height - 0.02)), (-0.3, -0.24, 1.0), 0.48, (1.0, 0.4, 0.0))
    add_fish(builder, BUCKET_CENTRE + Vector((0.06, 0.0, contents_height - 0.03)), (0.36, -0.1, 1.0), 0.42, (0.2, 1.0, 0.0))
    add_fish(builder, BUCKET_CENTRE + Vector((0.4, -0.2, 0.04)), (0.45, 1.0, 0.0), 0.5, (1.0, -0.45, 0.0))
    return builder.create_object("Bucket", collection, origin=BUCKET_CENTRE)


def main():
    scene = common.new_scene()
    random_source = random.Random(8)
    fishing_collection = common.create_collection(scene, "IceFishing")
    build_hole(fishing_collection, random_source)
    build_stool(fishing_collection, random_source)
    build_rod(fishing_collection, random_source)
    build_bucket(fishing_collection, random_source)
    common.centre_collection_horizontally(fishing_collection)
    common.finish_model(scene, OUTPUT_DIRECTORY, "IceFishing", [fishing_collection])
    common.render_model_previews(scene, OUTPUT_DIRECTORY, "icefishing", Vector((0.0, 0.0, 0.4)), 6.6)


main()

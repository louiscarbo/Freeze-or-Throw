import math
import pathlib
import random
import sys

from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import landmarks_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

DOME_RADIUS = 1.9
DOME_HEIGHT = 2.33
COURSE_ELEVATIONS = [0.0, 15.0, 29.0, 42.0, 54.0, 65.0, 75.0, 83.0]
COURSE_BLOCK_COUNTS = [14, 14, 12, 11, 9, 7, 5]
BLOCK_BEVEL = 0.06
BLOCK_RAISE_RANGE = (0.045, 0.115)
SHELL_INSET = 0.1
SHELL_SEGMENTS = 16
SHELL_ELEVATIONS = [0.0, 20.0, 40.0, 58.0, 74.0]
ICE_WINDOW_COURSE = 2
ICE_WINDOW_AZIMUTH_DEGREES = 62.0

TUNNEL_OUTER_HALF_WIDTH = 0.86
TUNNEL_OUTER_HEIGHT = 1.42
TUNNEL_OPENING_HALF_WIDTH = 0.56
TUNNEL_OPENING_HEIGHT = 1.08
TUNNEL_FRONT = -2.66
TUNNEL_MIDDLE = -2.08
TUNNEL_BACK = -1.4
TUNNEL_FRONT_BLOCKS = 7
TUNNEL_BACK_BLOCKS = 6
TUNNEL_REVEAL_DEPTH = 0.34

DOME_INSIDE_POINT = Vector((0.0, 0.0, 0.4))


def dome_normal(azimuth, elevation):
    return Vector((
        math.cos(elevation) * math.sin(azimuth) / DOME_RADIUS,
        -math.cos(elevation) * math.cos(azimuth) / DOME_RADIUS,
        math.sin(elevation) / DOME_HEIGHT,
    )).normalized()


def dome_position(azimuth, elevation, offset=0.0):
    horizontal_radius = DOME_RADIUS * math.cos(elevation)
    surface_point = Vector((
        horizontal_radius * math.sin(azimuth),
        -horizontal_radius * math.cos(azimuth),
        DOME_HEIGHT * math.sin(elevation),
    ))
    return surface_point + dome_normal(azimuth, elevation) * offset


def course_boundaries(block_count, phase, random_source):
    spacing = 2 * math.pi / block_count
    return [phase + (block_index + random_source.uniform(-0.14, 0.14)) * spacing for block_index in range(block_count)]


def add_dome_blocks(builder, random_source):
    phase = random_source.uniform(0.0, 1.0)
    top_boundaries = []
    for course_index, block_count in enumerate(COURSE_BLOCK_COUNTS):
        lower_elevation = math.radians(COURSE_ELEVATIONS[course_index])
        upper_elevation = math.radians(COURSE_ELEVATIONS[course_index + 1])
        phase += math.pi / block_count + random_source.uniform(-0.05, 0.05)
        boundaries = course_boundaries(block_count, phase, random_source)
        top_boundaries = boundaries
        window_index = None
        if course_index == ICE_WINDOW_COURSE:
            window_azimuth = math.radians(ICE_WINDOW_AZIMUTH_DEGREES)
            window_index = min(
                range(block_count),
                key=lambda block_index: abs(math.remainder(
                    (boundaries[block_index] + boundaries[(block_index + 1) % block_count]
                     + (2 * math.pi if block_index == block_count - 1 else 0.0)) / 2 - window_azimuth,
                    2 * math.pi,
                )),
            )
        for block_index in range(block_count):
            start_azimuth = boundaries[block_index]
            end_azimuth = boundaries[(block_index + 1) % block_count]
            if block_index == block_count - 1:
                end_azimuth += 2 * math.pi
            base_corners = [
                dome_position(start_azimuth, lower_elevation),
                dome_position(end_azimuth, lower_elevation),
                dome_position(end_azimuth, upper_elevation),
                dome_position(start_azimuth, upper_elevation),
            ]
            outward = dome_normal((start_azimuth + end_azimuth) / 2, (lower_elevation + upper_elevation) / 2)
            is_window = block_index == window_index
            builder.add_bevelled_panel(
                base_corners,
                outward,
                0.05 if is_window else random_source.uniform(*BLOCK_RAISE_RANGE),
                BLOCK_BEVEL,
                "Ice" if is_window else "Snow",
                "IceDeep" if is_window else "SnowShade",
            )
    cap_elevation = math.radians(COURSE_ELEVATIONS[-1])
    cap_corners = [dome_position(azimuth, cap_elevation) for azimuth in top_boundaries]
    builder.add_bevelled_panel(cap_corners, Vector((0.0, 0.0, 1.0)), 0.085, 0.05, "Snow", "SnowShade")


def add_dome_shell(builder):
    rings = []
    for elevation_degrees in SHELL_ELEVATIONS:
        elevation = math.radians(elevation_degrees)
        rings.append([
            dome_position(2 * math.pi * segment_index / SHELL_SEGMENTS, elevation, -SHELL_INSET)
            for segment_index in range(SHELL_SEGMENTS)
        ])
    apex = Vector((0.0, 0.0, DOME_HEIGHT - SHELL_INSET))
    builder.add_rings(rings, "SnowShade", end_point=apex)


def arch_point(angle, half_width, height, depth):
    return Vector((math.cos(angle) * half_width, depth, math.sin(angle) * height))


def arch_boundaries(block_count, random_source):
    boundaries = [0.0]
    for block_index in range(1, block_count):
        boundaries.append(math.pi * (block_index + random_source.uniform(-0.12, 0.12)) / block_count)
    boundaries.append(math.pi)
    return boundaries


def add_tunnel(builder, random_source):
    front_boundaries = arch_boundaries(TUNNEL_FRONT_BLOCKS, random_source)
    back_boundaries = arch_boundaries(TUNNEL_BACK_BLOCKS, random_source)
    for boundaries, near_depth, far_depth in (
        (front_boundaries, TUNNEL_FRONT, TUNNEL_MIDDLE),
        (back_boundaries, TUNNEL_MIDDLE, TUNNEL_BACK),
    ):
        for start_angle, end_angle in zip(boundaries, boundaries[1:]):
            middle_angle = (start_angle + end_angle) / 2
            outward = Vector((
                math.cos(middle_angle) / TUNNEL_OUTER_HALF_WIDTH,
                0.0,
                math.sin(middle_angle) / TUNNEL_OUTER_HEIGHT,
            ))
            base_corners = [
                arch_point(start_angle, TUNNEL_OUTER_HALF_WIDTH, TUNNEL_OUTER_HEIGHT, near_depth),
                arch_point(end_angle, TUNNEL_OUTER_HALF_WIDTH, TUNNEL_OUTER_HEIGHT, near_depth),
                arch_point(end_angle, TUNNEL_OUTER_HALF_WIDTH, TUNNEL_OUTER_HEIGHT, far_depth),
                arch_point(start_angle, TUNNEL_OUTER_HALF_WIDTH, TUNNEL_OUTER_HEIGHT, far_depth),
            ]
            builder.add_bevelled_panel(base_corners, outward, random_source.uniform(0.04, 0.09), BLOCK_BEVEL,
                                       "Snow", "SnowShade")

    for start_angle, end_angle in zip(front_boundaries, front_boundaries[1:]):
        base_corners = [
            arch_point(start_angle, TUNNEL_OUTER_HALF_WIDTH, TUNNEL_OUTER_HEIGHT, TUNNEL_FRONT),
            arch_point(end_angle, TUNNEL_OUTER_HALF_WIDTH, TUNNEL_OUTER_HEIGHT, TUNNEL_FRONT),
            arch_point(end_angle, TUNNEL_OPENING_HALF_WIDTH, TUNNEL_OPENING_HEIGHT, TUNNEL_FRONT),
            arch_point(start_angle, TUNNEL_OPENING_HALF_WIDTH, TUNNEL_OPENING_HEIGHT, TUNNEL_FRONT),
        ]
        builder.add_bevelled_panel(base_corners, Vector((0.0, -1.0, 0.0)), random_source.uniform(0.03, 0.055),
                                   0.045, "Snow", "SnowShade")

    reveal_depth = TUNNEL_FRONT + TUNNEL_REVEAL_DEPTH
    tunnel_axis_point = Vector((0.0, TUNNEL_FRONT + TUNNEL_REVEAL_DEPTH / 2, 0.3))
    for start_angle, end_angle in zip(front_boundaries, front_boundaries[1:]):
        builder.add_face(
            [
                arch_point(start_angle, TUNNEL_OPENING_HALF_WIDTH, TUNNEL_OPENING_HEIGHT, TUNNEL_FRONT),
                arch_point(end_angle, TUNNEL_OPENING_HALF_WIDTH, TUNNEL_OPENING_HEIGHT, TUNNEL_FRONT),
                arch_point(end_angle, TUNNEL_OPENING_HALF_WIDTH, TUNNEL_OPENING_HEIGHT, reveal_depth),
                arch_point(start_angle, TUNNEL_OPENING_HALF_WIDTH, TUNNEL_OPENING_HEIGHT, reveal_depth),
            ],
            "SnowShade",
            toward=tunnel_axis_point,
        )
    builder.add_face(
        [arch_point(angle, TUNNEL_OPENING_HALF_WIDTH, TUNNEL_OPENING_HEIGHT, reveal_depth) for angle in front_boundaries],
        "Charcoal",
        toward=Vector((0.0, TUNNEL_FRONT - 5.0, 0.5)),
    )

    shell_segments = 8
    shell_inset = 0.07
    for segment_index in range(shell_segments):
        start_angle = math.pi * segment_index / shell_segments
        end_angle = math.pi * (segment_index + 1) / shell_segments
        builder.add_face(
            [
                arch_point(start_angle, TUNNEL_OUTER_HALF_WIDTH - shell_inset, TUNNEL_OUTER_HEIGHT - shell_inset,
                           TUNNEL_FRONT + 0.05),
                arch_point(end_angle, TUNNEL_OUTER_HALF_WIDTH - shell_inset, TUNNEL_OUTER_HEIGHT - shell_inset,
                           TUNNEL_FRONT + 0.05),
                arch_point(end_angle, TUNNEL_OUTER_HALF_WIDTH - shell_inset, TUNNEL_OUTER_HEIGHT - shell_inset,
                           TUNNEL_BACK),
                arch_point(start_angle, TUNNEL_OUTER_HALF_WIDTH - shell_inset, TUNNEL_OUTER_HEIGHT - shell_inset,
                           TUNNEL_BACK),
            ],
            "SnowShade",
            away_from=Vector((0.0, (TUNNEL_FRONT + TUNNEL_BACK) / 2, 0.3)),
        )


def add_snow_skirt(builder, random_source):
    segment_count = 22
    tunnel_half_angle = math.asin((TUNNEL_OUTER_HALF_WIDTH + 0.05) / DOME_RADIUS)
    stations = []
    for segment_index in range(segment_count + 1):
        azimuth = tunnel_half_angle + (2 * math.pi - 2 * tunnel_half_angle) * segment_index / segment_count
        drift_height = random_source.uniform(0.14, 0.34)
        drift_width = random_source.uniform(0.28, 0.56)
        inner_point = dome_position(azimuth, math.asin(drift_height / DOME_HEIGHT), -0.04)
        outer_point = Vector((
            (DOME_RADIUS + drift_width) * math.sin(azimuth),
            -(DOME_RADIUS + drift_width) * math.cos(azimuth),
            0.0,
        ))
        stations.append((inner_point, outer_point))
    below_ground = Vector((0.0, 0.0, -3.0))
    for (inner_start, outer_start), (inner_end, outer_end) in zip(stations, stations[1:]):
        builder.add_face([inner_start, inner_end, outer_end, outer_start], "Snow", away_from=below_ground)

    for side_sign in (-1.0, 1.0):
        side_stations = []
        for depth in (TUNNEL_BACK - 0.3, -2.1, TUNNEL_FRONT + 0.12):
            drift_height = random_source.uniform(0.12, 0.26)
            drift_width = random_source.uniform(0.22, 0.4)
            wall_half_width = TUNNEL_OUTER_HALF_WIDTH * math.sqrt(1 - (drift_height / TUNNEL_OUTER_HEIGHT) ** 2)
            side_stations.append((
                Vector((side_sign * (wall_half_width - 0.04), depth, drift_height)),
                Vector((side_sign * (TUNNEL_OUTER_HALF_WIDTH + drift_width), depth, 0.0)),
            ))
        for (inner_start, outer_start), (inner_end, outer_end) in zip(side_stations, side_stations[1:]):
            builder.add_face([inner_start, inner_end, outer_end, outer_start], "Snow", away_from=below_ground)
        builder.add_mound(
            Vector((side_sign * 1.02, TUNNEL_FRONT + 0.1, 0.0)),
            (0.4, 0.34),
            random_source.uniform(0.16, 0.22),
            "Snow",
            random_source,
            rotation_degrees=random_source.uniform(0.0, 90.0),
        )
        builder.add_mound(
            Vector((side_sign * 1.14, TUNNEL_BACK - 0.42, 0.0)),
            (0.48, 0.4),
            random_source.uniform(0.26, 0.34),
            "Snow",
            random_source,
            rotation_degrees=random_source.uniform(0.0, 90.0),
        )


def build_igloo(collection):
    random_source = random.Random(27)
    builder = common.MeshBuilder()
    add_dome_shell(builder)
    add_dome_blocks(builder, random_source)
    add_tunnel(builder, random_source)
    add_snow_skirt(builder, random_source)
    return builder.create_object("Igloo", collection)


def main():
    scene = common.new_scene()
    igloo_collection = common.create_collection(scene, "Igloo")
    build_igloo(igloo_collection)
    common.finish_model(scene, OUTPUT_DIRECTORY, "Igloo", [igloo_collection])
    common.render_model_previews(scene, OUTPUT_DIRECTORY, "igloo", Vector((0.0, -0.3, 1.0)), 16.5)


main()

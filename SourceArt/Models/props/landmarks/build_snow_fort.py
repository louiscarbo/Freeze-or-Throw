import math
import pathlib
import random
import sys

from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import landmarks_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

WALL_RADIUS = 2.7
WALL_THICKNESS = 0.54
COURSE_HEIGHT = 0.36
COURSES = [
    {"start_degrees": -33.7, "end_degrees": 33.7, "cell_count": 5, "notch_index": None},
    {"start_degrees": -27.0, "end_degrees": 29.0, "cell_count": 4, "notch_index": None},
    {"start_degrees": -20.5, "end_degrees": 24.0, "cell_count": 4, "notch_index": 2},
]
BLOCK_BEVEL = 0.055
FLAG_HEIGHT = 1.62


def wall_point(angle, radius, height):
    return Vector((radius * math.sin(angle), WALL_RADIUS - radius * math.cos(angle), height))


def add_snow_block(builder, bottom_corners, top_corners, random_source, exposed_sides):
    bottom = [Vector(corner) for corner in bottom_corners]
    top = [Vector(corner) for corner in top_corners]
    inside_point = common.average_point(bottom + top)
    builder.add_bevelled_panel(top, Vector((0.0, 0.0, 1.0)), random_source.uniform(0.03, 0.05), BLOCK_BEVEL,
                               "Snow", "SnowShade")
    builder.add_face(bottom, "SnowShade", away_from=inside_point)
    for side_index in range(4):
        next_index = (side_index + 1) % 4
        side_corners = [bottom[side_index], bottom[next_index], top[next_index], top[side_index]]
        if side_index not in exposed_sides:
            builder.add_face(side_corners, "SnowShade", away_from=inside_point)
            continue
        outward = common.polygon_normal(side_corners)
        if outward.dot(common.average_point(side_corners) - inside_point) < 0:
            outward = -outward
        builder.add_bevelled_panel(side_corners, outward, random_source.uniform(0.03, 0.07), BLOCK_BEVEL,
                                   "Snow", "SnowShade")


def add_wall(builder, random_source):
    top_course_index = len(COURSES) - 1
    for course_index, course in enumerate(COURSES):
        cell_count = course["cell_count"]
        start_angle = math.radians(course["start_degrees"])
        end_angle = math.radians(course["end_degrees"])
        spacing = (end_angle - start_angle) / cell_count
        boundaries = [start_angle]
        for cell_index in range(1, cell_count):
            boundaries.append(start_angle + (cell_index + random_source.uniform(-0.1, 0.1)) * spacing)
        boundaries.append(end_angle)
        for cell_index in range(cell_count):
            if cell_index == course["notch_index"]:
                continue
            cell_start = boundaries[cell_index]
            cell_end = boundaries[cell_index + 1]
            radial_shift = random_source.uniform(-0.025, 0.025)
            thickness = WALL_THICKNESS + random_source.uniform(-0.03, 0.03)
            inner_radius = WALL_RADIUS + radial_shift - thickness / 2
            outer_radius = WALL_RADIUS + radial_shift + thickness / 2
            lower_height = course_index * COURSE_HEIGHT
            upper_height = lower_height + COURSE_HEIGHT
            if course_index == top_course_index:
                upper_height += random_source.uniform(-0.05, 0.03)
            exposed_sides = {0, 2}
            neighbours_missing_before = cell_index == 0 or cell_index - 1 == course["notch_index"]
            neighbours_missing_after = cell_index == cell_count - 1 or cell_index + 1 == course["notch_index"]
            if neighbours_missing_after:
                exposed_sides.add(1)
            if neighbours_missing_before:
                exposed_sides.add(3)
            bottom_corners = [
                wall_point(cell_start, inner_radius, lower_height),
                wall_point(cell_end, inner_radius, lower_height),
                wall_point(cell_end, outer_radius, lower_height),
                wall_point(cell_start, outer_radius, lower_height),
            ]
            top_corners = [
                wall_point(cell_start, inner_radius, upper_height),
                wall_point(cell_end, inner_radius, upper_height),
                wall_point(cell_end, outer_radius, upper_height),
                wall_point(cell_start, outer_radius, upper_height),
            ]
            add_snow_block(builder, bottom_corners, top_corners, random_source, exposed_sides)


def add_loose_block(builder, random_source):
    half_length = 0.3
    half_width = 0.2
    block_height = 0.34
    placement = (
        Matrix.Translation(Vector((1.25, -0.85, 0.0)))
        @ Matrix.Rotation(math.radians(28.0), 4, "Z")
        @ Matrix.Rotation(math.radians(9.0), 4, "Y")
    )
    footprint = [(-half_length, -half_width), (half_length, -half_width), (half_length, half_width), (-half_length, half_width)]
    bottom_corners = [placement @ Vector((corner_x, corner_y, 0.0)) for corner_x, corner_y in footprint]
    for bottom_corner in bottom_corners:
        bottom_corner.z = max(bottom_corner.z, 0.0)
    top_corners = [placement @ Vector((corner_x, corner_y, block_height)) for corner_x, corner_y in footprint]
    add_snow_block(builder, bottom_corners, top_corners, random_source, {0, 1, 2, 3})


def add_foot_drifts(builder, random_source):
    drift_placements = [
        (-30.0, 0.3, (0.46, 0.3, 0.2)),
        (-12.0, 0.32, (0.55, 0.28, 0.17)),
        (8.0, 0.3, (0.44, 0.27, 0.16)),
        (27.0, 0.3, (0.5, 0.3, 0.21)),
        (-38.0, 0.0, (0.34, 0.4, 0.26)),
        (38.0, 0.0, (0.34, 0.38, 0.24)),
    ]
    for angle_degrees, outward_distance, radii in drift_placements:
        angle = math.radians(angle_degrees)
        centre = wall_point(angle, WALL_RADIUS + outward_distance, 0.0)
        builder.add_mound(centre, (radii[0], radii[1]), radii[2], "Snow", random_source,
                          rotation_degrees=angle_degrees)


def build_flag(collection):
    builder = common.MeshBuilder()
    pole_angle = math.radians(-31.0)
    pole_base = wall_point(pole_angle, WALL_RADIUS, COURSE_HEIGHT * 0.6)
    pole_top = Vector((pole_base.x - 0.04, pole_base.y, FLAG_HEIGHT))
    builder.add_stick(pole_base, pole_top, 0.03, 0.022, 5, "PropWood")
    pennant_top = pole_top + Vector((0.0, 0.0, -0.04))
    pennant_bottom = pole_top + Vector((0.0, 0.0, -0.34))
    pennant_tip = pole_top + Vector((0.46, -0.08, -0.2))
    thickness_offset = Vector((0.0, 0.007, 0.0))
    builder.add_face(
        [pennant_top - thickness_offset, pennant_bottom - thickness_offset, pennant_tip - thickness_offset],
        "KnitNeutral",
        toward=pennant_top - Vector((0.0, 5.0, 0.0)),
        texture_along=Vector((0.0, 0.0, 1.0)),
    )
    builder.add_face(
        [pennant_top + thickness_offset, pennant_bottom + thickness_offset, pennant_tip + thickness_offset],
        "KnitNeutral",
        toward=pennant_top + Vector((0.0, 5.0, 0.0)),
        texture_along=Vector((0.0, 0.0, 1.0)),
    )
    return builder


def build_snow_fort(collection):
    random_source = random.Random(11)
    wall_builder = common.MeshBuilder()
    add_wall(wall_builder, random_source)
    add_loose_block(wall_builder, random_source)
    add_foot_drifts(wall_builder, random_source)
    flag_builder = build_flag(collection)

    minimum_corner, maximum_corner = wall_builder.bounds()
    centring_offset = Vector((
        -(minimum_corner.x + maximum_corner.x) / 2,
        -(minimum_corner.y + maximum_corner.y) / 2,
        0.0,
    ))
    wall_builder.translate(centring_offset)
    flag_builder.translate(centring_offset)
    wall_builder.create_object("Wall", collection)
    flag_builder.create_object("Flag", collection, origin=flag_builder.base_centre())


def main():
    scene = common.new_scene()
    fort_collection = common.create_collection(scene, "SnowFort")
    build_snow_fort(fort_collection)
    common.finish_model(scene, OUTPUT_DIRECTORY, "SnowFort", [fort_collection])
    common.render_model_previews(scene, OUTPUT_DIRECTORY, "snowfort", Vector((0.0, 0.0, 0.6)), 12.5)


main()

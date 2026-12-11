import math
import pathlib
import random
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import gameplay_common as common

PLATE_COUNT = 9
PLATE_GAP_RADIANS = 0.05
MAXIMUM_RIM_HEIGHT = 0.115
WATER_HEIGHT = 0.012
INNER_WALL_WIDTH = 0.15
OUTER_RADIUS_RANGE = (1.1, 1.29)
RING_SAMPLES = 36


def hole_radius(angle):
    return 0.9 + 0.08 * math.sin(2 * angle + 1.3) + 0.045 * math.sin(5 * angle + 0.4)


def polar(radius, angle, height):
    return Vector((math.cos(angle) * radius, math.sin(angle) * radius, height))


def build_hole(collection):
    random_source = random.Random(11)
    builder = common.MeshBuilder(["Snow", "Ice", "IceDeep", "WaterDark"])

    widths = [random_source.uniform(0.75, 1.3) for _ in range(PLATE_COUNT)]
    total_width = sum(widths)
    start_angle = 0.3
    for plate_index, width in enumerate(widths):
        sector = 2 * math.pi * width / total_width
        first_angle = start_angle + PLATE_GAP_RADIANS / 2
        last_angle = start_angle + sector - PLATE_GAP_RADIANS / 2
        middle_angle = (first_angle + last_angle) / 2
        start_angle += sector

        inner_height = random_source.uniform(0.07, MAXIMUM_RIM_HEIGHT)
        outer_height = random_source.uniform(0.02, 0.05)
        outer_angles = [first_angle, middle_angle + random_source.uniform(-0.12, 0.12) * sector, last_angle]
        outer_radii = [random_source.uniform(*OUTER_RADIUS_RANGE) for _ in outer_angles]
        inner_angles = [last_angle, middle_angle, first_angle]

        middle_direction = Vector((math.cos(middle_angle), math.sin(middle_angle), 0.0))
        inner_reach = hole_radius(middle_angle)
        outer_reach = sum(outer_radii) / len(outer_radii)

        def plate_height(point):
            fraction = (point.dot(middle_direction) - inner_reach) / (outer_reach - inner_reach)
            return min(max(inner_height + (outer_height - inner_height) * fraction, 0.015), MAXIMUM_RIM_HEIGHT)

        top_outline = []
        bottom_outline = []
        for angle, radius in zip(outer_angles, outer_radii):
            flat_point = polar(radius, angle, 0.0)
            top_outline.append(Vector((flat_point.x, flat_point.y, plate_height(flat_point))))
            bottom_outline.append(polar(radius + 0.02, angle, 0.0))
        for angle in inner_angles:
            flat_point = polar(hole_radius(angle), angle, 0.0)
            top_outline.append(Vector((flat_point.x, flat_point.y, plate_height(flat_point))))
            bottom_outline.append(polar(hole_radius(angle) - INNER_WALL_WIDTH, angle, WATER_HEIGHT))
        top_material = "Ice" if plate_index % 3 == 1 else "Snow"
        common.add_prism(builder, top_outline, bottom_outline, top_material, "IceDeep")

    ring_outer = []
    ring_inner = []
    for sample_index in range(RING_SAMPLES):
        angle = 2 * math.pi * sample_index / RING_SAMPLES
        ring_outer.append(builder.mesh.verts.new(polar(hole_radius(angle) + 0.05, angle, 0.02)))
        ring_inner.append(builder.mesh.verts.new(polar(hole_radius(angle) - INNER_WALL_WIDTH, angle, WATER_HEIGHT)))
    for sample_index in range(RING_SAMPLES):
        next_sample = (sample_index + 1) % RING_SAMPLES
        builder.add_face(
            (ring_outer[sample_index], ring_outer[next_sample], ring_inner[next_sample], ring_inner[sample_index]),
            "IceDeep",
        )
    water_outline = [
        builder.mesh.verts.new(polar(
            hole_radius(2 * math.pi * sample_index / RING_SAMPLES) - INNER_WALL_WIDTH,
            2 * math.pi * sample_index / RING_SAMPLES,
            WATER_HEIGHT,
        ))
        for sample_index in range(RING_SAMPLES)
    ]
    builder.add_face(tuple(water_outline), "WaterDark")

    return common.finish_object("IceHole", builder, collection)


def main():
    scene = common.start_scene()
    collection = common.create_collection(scene, "IceHole")
    build_hole(collection)
    bpy.context.view_layer.update()
    common.print_statistics(collection)
    common.export_collection_as_fbx(scene, collection, common.GROUP_DIRECTORY / "IceHole.fbx")
    common.save_blend(common.GROUP_DIRECTORY / "IceHole.blend")
    common.render_standard_previews(scene, "ice-hole", target_height=0.0, distance=9.0, front_elevation=24.0)


main()

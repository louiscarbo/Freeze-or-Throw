import math
import pathlib
import random
import sys

from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import landmarks_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

STONE_COUNT = 9
STONE_RING_RADIUS = 0.45
ASH_RADIUS = 0.37
TEEPEE_LOG_COUNT = 4
TEEPEE_FOOT_RADIUS = 0.31
TEEPEE_TOP_HEIGHT = 0.52
FLAME_BASE_HEIGHT = 0.1

SEAT_LENGTH = 1.1
SEAT_RADIUS = 0.22
SEAT_SIDE_COUNT = 8
SEAT_PREVIEW_PLACEMENTS = [(205.0, 1.22), (332.0, 1.18), (88.0, 1.26)]


def build_fire_pit(collection, random_source):
    builder = common.MeshBuilder()
    ash_outline = []
    for point_index in range(9):
        angle = 2 * math.pi * point_index / 9
        reach = ASH_RADIUS * (1 + random_source.uniform(-0.08, 0.08))
        ash_outline.append(Vector((math.cos(angle) * reach, math.sin(angle) * reach, 0.02)))
    builder.add_face(ash_outline, "Charcoal", away_from=Vector((0.0, 0.0, -1.0)))

    for stone_index in range(STONE_COUNT):
        angle = 2 * math.pi * (stone_index + random_source.uniform(-0.12, 0.12)) / STONE_COUNT
        ring_radius = STONE_RING_RADIUS + random_source.uniform(-0.025, 0.025)
        radii = (random_source.uniform(0.15, 0.2), random_source.uniform(0.11, 0.14), random_source.uniform(0.11, 0.17))
        builder.add_rock(
            Vector((math.cos(angle) * ring_radius, math.sin(angle) * ring_radius, radii[2] * 0.5)),
            radii,
            "StoneDark" if stone_index % 3 == 1 else "Stone",
            random_source,
            rotation_degrees=math.degrees(angle) + 90.0 + random_source.uniform(-18.0, 18.0),
            floor_height=0.0,
        )

    for log_index in range(TEEPEE_LOG_COUNT):
        angle = math.radians(45.0 + 360.0 * log_index / TEEPEE_LOG_COUNT + random_source.uniform(-10.0, 10.0))
        outward = Vector((math.cos(angle), math.sin(angle), 0.0))
        sideways = Vector((-math.sin(angle), math.cos(angle), 0.0))
        foot = outward * TEEPEE_FOOT_RADIUS + Vector((0.0, 0.0, 0.06))
        top = outward * -0.08 + sideways * 0.055 + Vector((0.0, 0.0, TEEPEE_TOP_HEIGHT + random_source.uniform(-0.03, 0.04)))
        builder.add_stick(foot, top, 0.07, 0.056, 6, "PropWoodDark", cap_material_name="PropWood",
                          phase_degrees=random_source.uniform(0.0, 60.0))
    return builder.create_object("FirePit", collection)


def add_flame_tongue(builder, base_centre, profile, tip, side_count, random_source, twist_degrees_per_ring, sway,
                     core_band_count=1):
    rings = common.lathe_rings(
        base_centre,
        profile,
        side_count,
        random_source=random_source,
        radius_jitter=0.1,
        twist_degrees_per_ring=twist_degrees_per_ring,
        phase_degrees=random_source.uniform(0.0, 60.0),
    )
    for ring, ring_sway in zip(rings, sway):
        for point in ring:
            point.x += ring_sway[0]
            point.y += ring_sway[1]
    band_materials = ["FlameCore"] * core_band_count + ["Flame"] * (len(profile) - 1 - core_band_count)
    builder.add_rings(rings, band_materials, start_cap_material_name="FlameCore", end_point=Vector(base_centre) + Vector(tip))


def build_flame(collection, random_source):
    builder = common.MeshBuilder()
    base_centre = Vector((0.0, 0.0, FLAME_BASE_HEIGHT))
    add_flame_tongue(
        builder,
        base_centre,
        [(0.12, 0.0), (0.21, 0.13), (0.235, 0.3), (0.17, 0.5), (0.085, 0.7)],
        (0.13, 0.04, 0.93),
        6,
        random_source,
        22.0,
        [(0.0, 0.0), (-0.015, 0.0), (-0.04, 0.01), (-0.03, 0.02), (0.035, 0.03)],
        core_band_count=2,
    )
    add_flame_tongue(
        builder,
        base_centre + Vector((0.13, -0.08, 0.02)),
        [(0.07, 0.0), (0.11, 0.12), (0.08, 0.28)],
        (0.13, -0.05, 0.52),
        5,
        random_source,
        20.0,
        [(0.0, 0.0), (0.03, -0.015), (0.07, -0.03)],
    )
    add_flame_tongue(
        builder,
        base_centre + Vector((-0.12, 0.08, 0.02)),
        [(0.065, 0.0), (0.1, 0.11), (0.07, 0.24)],
        (-0.03, 0.05, 0.44),
        5,
        random_source,
        -20.0,
        [(0.0, 0.0), (-0.035, 0.02), (-0.06, 0.04)],
    )
    return builder.create_object("Flame", collection, origin=base_centre)


def seat_ring(station, radius, centre_height, random_source):
    ring = []
    for side_index in range(SEAT_SIDE_COUNT):
        angle = 2 * math.pi * (side_index + 0.5) / SEAT_SIDE_COUNT
        reach = radius * (1 + random_source.uniform(-0.05, 0.05))
        ring.append(Vector((
            station,
            math.cos(angle) * reach,
            max(centre_height + math.sin(angle) * reach, 0.0),
        )))
    return ring


def build_log_seat(collection, random_source):
    builder = common.MeshBuilder()
    stations = [-SEAT_LENGTH / 2, -0.19, 0.17, SEAT_LENGTH / 2]
    station_radii = [SEAT_RADIUS * 0.97, SEAT_RADIUS * 1.03, SEAT_RADIUS, SEAT_RADIUS * 0.93]
    centre_height = SEAT_RADIUS * 0.94
    rings = [
        seat_ring(station, radius, centre_height + random_source.uniform(-0.012, 0.012), random_source)
        for station, radius in zip(stations, station_radii)
    ]
    builder.add_rings(rings, "PropWoodDark", start_cap_material_name="PropWood", end_cap_material_name="PropWood")

    stub_foot = Vector((0.24, -SEAT_RADIUS * 0.72, centre_height + SEAT_RADIUS * 0.5))
    stub_top = stub_foot + Vector((0.05, -0.11, 0.09))
    builder.add_stick(stub_foot, stub_top, 0.05, 0.042, 5, "PropWoodDark", cap_material_name="PropWood")

    snow_stations = [-0.5, -0.27, -0.02, 0.24, 0.49]
    snow_angles_degrees = [18.0, 42.0, 68.0, 92.0, 116.0, 141.0, 164.0]
    snow_rows = []
    for station in snow_stations:
        row = []
        droop = random_source.uniform(-9.0, 9.0)
        for angle_index, angle_degrees in enumerate(snow_angles_degrees):
            is_edge = angle_index in (0, len(snow_angles_degrees) - 1)
            angle = math.radians(angle_degrees + (droop if is_edge else 0.0))
            reach = SEAT_RADIUS * 1.03 + (-0.02 if is_edge else random_source.uniform(0.05, 0.085))
            row.append(Vector((station, math.cos(angle) * reach, centre_height + math.sin(angle) * reach)))
        snow_rows.append(row)
    builder.add_rings(snow_rows, "Snow", start_cap_material_name="Snow", end_cap_material_name="Snow", closed=False)
    return builder.create_object("LogSeat", collection)


def main():
    scene = common.new_scene()
    random_source = random.Random(5)
    campfire_collection = common.create_collection(scene, "Campfire")
    seat_collection = common.create_collection(scene, "LogSeat")
    build_fire_pit(campfire_collection, random_source)
    build_flame(campfire_collection, random_source)
    seat_object = build_log_seat(seat_collection, random_source)
    common.finish_model(scene, OUTPUT_DIRECTORY, "Campfire", [campfire_collection, seat_collection])

    camera = common.build_preview_stage(scene)
    for campfire_object in campfire_collection.objects:
        campfire_object.hide_render = True
    common.render_shot(scene, camera, OUTPUT_DIRECTORY / "preview-logseat-front.png", Vector((0.0, 0.0, 0.28)), 28.0, 17.0, 4.6)
    common.render_shot(scene, camera, OUTPUT_DIRECTORY / "preview-logseat-game.png", Vector((0.0, 0.0, 0.25)), 20.0, 50.0, 4.6)

    for campfire_object in campfire_collection.objects:
        campfire_object.hide_render = False
    seat_object.hide_render = True
    for angle_degrees, distance in SEAT_PREVIEW_PLACEMENTS:
        angle = math.radians(angle_degrees)
        common.place_collection_copy(
            scene,
            seat_collection,
            Vector((math.cos(angle) * distance, math.sin(angle) * distance, 0.0)),
            rotation_degrees=angle_degrees + 90.0,
        )
    common.render_shot(scene, camera, OUTPUT_DIRECTORY / "preview-campfire-front.png", Vector((0.0, 0.0, 0.42)), 20.0, 17.0, 10.5)
    common.render_shot(scene, camera, OUTPUT_DIRECTORY / "preview-campfire-game.png", Vector((0.0, 0.0, 0.3)), 14.0, 50.0, 10.5)
    common.render_shot(scene, camera, OUTPUT_DIRECTORY / "preview-campfire-close.png", Vector((0.0, 0.0, 0.45)), 20.0, 22.0, 4.6)


main()

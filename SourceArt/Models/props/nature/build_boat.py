import pathlib
import random
import sys

from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

HULL_THICKNESS = 0.075
FLOOR_RISE = 0.09
COCKPIT_FIRST_STATION = 2
COCKPIT_LAST_STATION = 7
OARLOCK_POSITION = 0.3
OAR_SHAFT_RADIUS = 0.045

HULL_STATIONS = [
    (-1.40, 0.035, 0.16, 0.58),
    (-1.18, 0.20, -0.02, 0.52),
    (-0.90, 0.37, -0.13, 0.46),
    (-0.50, 0.52, -0.19, 0.40),
    (0.00, 0.60, -0.21, 0.37),
    (0.50, 0.60, -0.21, 0.37),
    (0.95, 0.54, -0.18, 0.39),
    (1.28, 0.46, -0.12, 0.42),
    (1.40, 0.43, -0.08, 0.43),
]


def section_profile(half_width, bottom, top):
    depth = top - bottom
    half_profile = [
        (-half_width, top),
        (-half_width * 0.95, top - depth * 0.45),
        (-half_width * 0.6, bottom + depth * 0.1),
    ]
    return half_profile + [(0.0, bottom)] + [(-across, height) for across, height in reversed(half_profile)]


def profile_distances(profile):
    distances = [0.0]
    for index in range(1, len(profile)):
        distances.append(distances[-1] + (Vector(profile[index]) - Vector(profile[index - 1])).length)
    return distances


def build_hull(builder):
    tile = common.WOOD_TILE_METRES
    outer_rings = []
    inner_rings = {}
    outer_texture = []
    inner_texture = {}
    for station_index, (along, half_width, keel, gunwale) in enumerate(HULL_STATIONS):
        outer_profile = section_profile(half_width, keel, gunwale)
        outer_rings.append([builder.add_vertex((across, along, height)) for across, height in outer_profile])
        outer_texture.append([(distance / tile, along / tile) for distance in profile_distances(outer_profile)])
        if COCKPIT_FIRST_STATION <= station_index <= COCKPIT_LAST_STATION:
            inner_profile = section_profile(half_width - HULL_THICKNESS, keel + FLOOR_RISE, gunwale)
            inner_rings[station_index] = [
                builder.add_vertex((across, along, height)) for across, height in inner_profile
            ]
            inner_texture[station_index] = [
                (distance / tile + 3.3, along / tile + 1.7) for distance in profile_distances(inner_profile)
            ]
    last_profile_index = len(outer_rings[0]) - 1

    def planar_texture(vertices, first_axis, second_axis):
        return [(vertex.co[first_axis] / tile + 0.4, vertex.co[second_axis] / tile + 0.9) for vertex in vertices]

    for station_index in range(len(HULL_STATIONS) - 1):
        current_ring = outer_rings[station_index]
        next_ring = outer_rings[station_index + 1]
        for profile_index in range(last_profile_index):
            is_top_strake = profile_index in (0, last_profile_index - 1)
            builder.add_face(
                [current_ring[profile_index], current_ring[profile_index + 1],
                 next_ring[profile_index + 1], next_ring[profile_index]],
                "Carrot" if is_top_strake else "PropWood",
                [outer_texture[station_index][profile_index], outer_texture[station_index][profile_index + 1],
                 outer_texture[station_index + 1][profile_index + 1], outer_texture[station_index + 1][profile_index]],
            )

        if station_index < COCKPIT_FIRST_STATION - 1 or station_index > COCKPIT_LAST_STATION:
            deck = [current_ring[0], current_ring[last_profile_index], next_ring[last_profile_index], next_ring[0]]
            builder.add_face(deck, "PropWood", planar_texture(deck, 0, 1))
        elif station_index == COCKPIT_FIRST_STATION - 1:
            inner_ring = inner_rings[COCKPIT_FIRST_STATION]
            deck = [current_ring[0], current_ring[last_profile_index], next_ring[last_profile_index],
                    inner_ring[last_profile_index], inner_ring[0], next_ring[0]]
            builder.add_face(deck, "PropWood", planar_texture(deck, 0, 1))
        elif station_index == COCKPIT_LAST_STATION:
            inner_ring = inner_rings[COCKPIT_LAST_STATION]
            deck = [current_ring[0], inner_ring[0], inner_ring[last_profile_index],
                    current_ring[last_profile_index], next_ring[last_profile_index], next_ring[0]]
            builder.add_face(deck, "PropWood", planar_texture(deck, 0, 1))
        else:
            current_inner = inner_rings[station_index]
            next_inner = inner_rings[station_index + 1]
            for profile_index in (0, last_profile_index):
                rim = [current_ring[profile_index], current_inner[profile_index],
                       next_inner[profile_index], next_ring[profile_index]]
                builder.add_face(rim, "PropWoodDark", planar_texture(rim, 0, 1))
            for profile_index in range(last_profile_index):
                builder.add_face(
                    [current_inner[profile_index], current_inner[profile_index + 1],
                     next_inner[profile_index + 1], next_inner[profile_index]],
                    "PropWoodDark",
                    [inner_texture[station_index][profile_index], inner_texture[station_index][profile_index + 1],
                     inner_texture[station_index + 1][profile_index + 1],
                     inner_texture[station_index + 1][profile_index]],
                )

    for bulkhead_station in (COCKPIT_FIRST_STATION, COCKPIT_LAST_STATION):
        bulkhead = inner_rings[bulkhead_station]
        builder.add_face(bulkhead, "PropWoodDark", planar_texture(bulkhead, 2, 0))
    builder.add_face(outer_rings[0], "PropWood", planar_texture(outer_rings[0], 2, 0))
    builder.add_face(outer_rings[-1], "PropWood", planar_texture(outer_rings[-1], 2, 0))


def gunwale_at(along):
    for station_index in range(len(HULL_STATIONS) - 1):
        start = HULL_STATIONS[station_index]
        end = HULL_STATIONS[station_index + 1]
        if start[0] <= along <= end[0]:
            fraction = (along - start[0]) / (end[0] - start[0])
            return start[1] + (end[1] - start[1]) * fraction, start[3] + (end[3] - start[3]) * fraction
    return HULL_STATIONS[-1][1], HULL_STATIONS[-1][3]


def build_oar(collection, name, side_sign, seed):
    builder = common.MeshBuilder(seed=seed)
    half_width, gunwale = gunwale_at(OARLOCK_POSITION)
    pivot = Vector((side_sign * (half_width - 0.02), OARLOCK_POSITION, gunwale + OAR_SHAFT_RADIUS + 0.035))
    direction = Vector((side_sign * 0.84, 0.5, 0.2)).normalized()
    handle_end = pivot - direction * 0.5
    blade_start = pivot + direction * 0.95
    blade_end = pivot + direction * 1.5
    common.add_sweep(
        builder,
        [handle_end, handle_end + direction * 0.2, handle_end + direction * 0.22, blade_start],
        common.round_profile(OAR_SHAFT_RADIUS, 6),
        "PropWood",
        scales=[0.8, 0.8, 1.0, 1.0],
    )
    blade_side = direction.cross(Vector((0.0, 0.0, 1.0))).normalized()
    blade_normal = blade_side.cross(direction).normalized()
    common.add_sweep(
        builder,
        [blade_start - direction * 0.06, blade_start + direction * 0.12, blade_end - direction * 0.05, blade_end],
        common.rectangle_profile(0.24, 0.05),
        "PropWood",
        up_reference=blade_normal,
        scales=[(0.4, 1.4), (1.0, 1.0), (1.0, 0.9), (0.8, 0.8)],
    )
    common.add_sweep(
        builder,
        [blade_end - direction * 0.14, blade_end + direction * 0.004],
        common.rectangle_profile(0.245, 0.054),
        "Carrot",
        up_reference=blade_normal,
        scales=[(1.0, 0.92), (0.8, 0.82)],
    )
    builder.to_object(name, collection, origin=pivot)
    return pivot


def build_boat(scene):
    random_source = random.Random(91)
    collection = common.create_collection(scene, "RowingBoat")
    hull_builder = common.MeshBuilder(seed=91)
    build_hull(hull_builder)

    bench_half_width, bench_gunwale = gunwale_at(0.2)
    common.add_box(
        hull_builder, (0.0, 0.2, bench_gunwale - 0.13), (bench_half_width * 2 - 0.1, 0.3, 0.06), "PropWood",
        jitter=0.006,
    )
    stern_half_width, stern_gunwale = gunwale_at(1.08)
    common.add_box(
        hull_builder, (0.0, 1.08, stern_gunwale - 0.13), (stern_half_width * 2 - 0.1, 0.34, 0.06), "PropWood",
        jitter=0.006,
    )
    for side_sign in (-1, 1):
        half_width, gunwale = gunwale_at(OARLOCK_POSITION)
        for along_offset in (-0.075, 0.075):
            common.add_box(
                hull_builder,
                (side_sign * (half_width - HULL_THICKNESS / 2), OARLOCK_POSITION + along_offset, gunwale + 0.06),
                (0.05, 0.045, 0.16), "Charcoal",
            )
    common.add_sweep(
        hull_builder,
        [Vector((0.0, -1.24, 0.555)), Vector((0.0, -1.24, 0.66))],
        common.round_profile(0.05, 6), "Charcoal", scales=[1.0, 0.8],
    )
    hull_builder.to_object("Hull", collection)

    snow_builder = common.MeshBuilder(seed=92)
    for centre, radii in (
        ((0.08, -0.52, -0.06), (0.3, 0.36, 0.13)),
        ((-0.16, -0.22, -0.08), (0.2, 0.22, 0.09)),
        ((0.2, 1.08, stern_gunwale - 0.09), (0.2, 0.15, 0.07)),
        ((0.0, -1.1, 0.53), (0.13, 0.18, 0.05)),
    ):
        common.add_blob(
            snow_builder, centre, radii, "Snow", seed=random_source.randrange(10000), subdivisions=1,
            tangent_jitter=0.25, radial_jitter=0.18, floor_height=centre[2] - radii[2] * 0.35,
            orientation=common.rotation_about_z(random_source.uniform(0.0, 180.0)),
        )
    snow_builder.to_object("SnowCap", collection)

    build_oar(collection, "OarLeft", -1, 93)
    build_oar(collection, "OarRight", 1, 94)
    return collection


def build_all(scene):
    return {"RowingBoat": build_boat(scene)}


def main():
    scene = common.start_scene()
    collections = build_all(scene)
    for name, collection in collections.items():
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, OUTPUT_DIRECTORY / f"{name}.fbx")
    common.save_blend(OUTPUT_DIRECTORY / "RowingBoat.blend")
    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY, stage_scale=1.5)
    stage.render_model(
        "RowingBoat", collections["RowingBoat"], list(collections.values()), ground="water", front_azimuth=40.0,
        front_elevation=20.0, margin=1.1,
    )


if __name__ == "__main__":
    main()

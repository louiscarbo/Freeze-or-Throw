import pathlib
import random
import sys

from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

DARK_BASE_FRACTION = 0.2
DARK_FACET_CHANCE = 0.18
SNOW_DRIFT_DIRECTION = Vector((0.55, 0.83, 0.0))

ROCK_SPECIFICATIONS = {
    "RockSmall": [
        {"offset": (0.0, 0.0), "radii": (0.4, 0.32, 0.27), "seed": 11, "turn": 20.0, "tilt": (6.0, -4.0),
         "cuts": 5, "sink": 0.3, "snow_line": 0.86, "snow_thickness": 0.06},
    ],
    "RockMedium": [
        {"offset": (0.0, 0.0), "radii": (0.8, 0.62, 0.56), "seed": 23, "turn": -35.0, "tilt": (-12.0, 8.0),
         "cuts": 7, "sink": 0.3, "snow_line": 0.72, "snow_thickness": 0.09},
    ],
    "RockLarge": [
        {"offset": (0.0, 0.0), "radii": (1.34, 1.1, 1.02), "seed": 37, "turn": 15.0, "tilt": (7.0, 11.0),
         "cuts": 9, "sink": 0.35, "snow_line": 0.76, "snow_thickness": 0.13},
    ],
    "RockCluster": [
        {"offset": (-0.5, 0.2), "radii": (0.98, 0.84, 0.78), "seed": 41, "turn": 50.0, "tilt": (-6.0, 9.0),
         "cuts": 7, "sink": 0.3, "snow_line": 0.74, "snow_thickness": 0.1},
        {"offset": (0.52, -0.02), "radii": (0.74, 0.62, 0.52), "seed": 59, "turn": -20.0, "tilt": (9.0, -7.0),
         "cuts": 6, "sink": 0.3, "snow_line": 0.72, "snow_thickness": 0.08},
        {"offset": (-0.02, -0.56), "radii": (0.5, 0.42, 0.34), "seed": 67, "turn": 80.0, "tilt": (4.0, 5.0),
         "cuts": 5, "sink": 0.3, "snow_line": 0.78, "snow_thickness": 0.06},
    ],
}


def add_boulder(rock_builder, cap_builder, specification):
    random_source = random.Random(specification["seed"])
    radii = Vector(specification["radii"])
    sphere_mesh = common.build_jittered_sphere(
        random_source, subdivisions=2, tangent_jitter=0.16, radial_jitter=0.12, flat_cuts=specification["cuts"]
    )
    orientation = common.rotation_from_euler_degrees(
        specification["tilt"][0], specification["tilt"][1], specification["turn"]
    )
    centre = Vector((
        specification["offset"][0],
        specification["offset"][1],
        radii.z * (1.0 - specification["sink"]),
    ))
    height = radii.z * (2.0 - specification["sink"])

    rock_vertices = {}
    cap_vertices = {}
    snow_weights = {}
    for vertex in sphere_mesh.verts:
        local_position = Vector((vertex.co.x * radii.x, vertex.co.y * radii.y, vertex.co.z * radii.z))
        position = centre + orientation @ local_position
        position.z = max(position.z, 0.0)
        rock_vertices[vertex.index] = rock_builder.add_vertex(position)

        outward = (orientation @ Vector((vertex.co.x / radii.x, vertex.co.y / radii.y, vertex.co.z / radii.z))).normalized()
        weight = (
            (outward.z + outward.dot(SNOW_DRIFT_DIRECTION) * 0.3 - specification["snow_line"]) / 0.2
            + random_source.uniform(-0.3, 0.3)
        )
        weight = max(-1.0, min(1.0, weight))
        snow_weights[vertex.index] = weight
        push_direction = (outward * 0.55 + Vector((0.0, 0.0, 0.45))).normalized()
        if weight > 0.0:
            cap_position = position + push_direction * specification["snow_thickness"] * (0.35 + 0.65 * weight)
        else:
            cap_position = position - outward * min(radii) * 0.1
        cap_position.z = max(cap_position.z, 0.0)
        cap_vertices[vertex.index] = cap_builder.add_vertex(cap_position)

    for face in sphere_mesh.faces:
        vertex_indices = [vertex.index for vertex in face.verts]
        rock_face = rock_builder.add_face([rock_vertices[index] for index in vertex_indices], "Stone")
        rock_face.normal_update()
        face_centre = rock_face.calc_center_median()
        is_base = face_centre.z < height * DARK_BASE_FRACTION
        if is_base or random_source.random() < DARK_FACET_CHANCE:
            rock_face.material_index = rock_builder.material_index("StoneDark")
        if any(snow_weights[index] > 0.0 for index in vertex_indices):
            cap_face = cap_builder.add_face([cap_vertices[index] for index in vertex_indices], "Snow")
            cap_face.normal_update()
            if cap_face.normal.dot(cap_face.calc_center_median() - centre) < 0.0:
                cap_face.normal_flip()
    sphere_mesh.free()


def centre_builders_horizontally(builders):
    positions = [vertex.co for builder in builders for vertex in builder.mesh.verts]
    centre_x = (min(position.x for position in positions) + max(position.x for position in positions)) / 2
    centre_y = (min(position.y for position in positions) + max(position.y for position in positions)) / 2
    for position in positions:
        position.x -= centre_x
        position.y -= centre_y


def build_rock(scene, name):
    collection = common.create_collection(scene, name)
    rock_builder = common.MeshBuilder(seed=1)
    cap_builder = common.MeshBuilder(seed=2)
    for specification in ROCK_SPECIFICATIONS[name]:
        add_boulder(rock_builder, cap_builder, specification)
    centre_builders_horizontally([rock_builder, cap_builder])
    rock_builder.to_object("Rock", collection)
    cap_builder.to_object("SnowCap", collection, recalculate_normals=False, allow_open_edges=True)
    return collection


def build_all(scene):
    return {name: build_rock(scene, name) for name in ROCK_SPECIFICATIONS}


def main():
    scene = common.start_scene()
    collections = build_all(scene)
    for name, collection in collections.items():
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, OUTPUT_DIRECTORY / f"{name}.fbx")
    common.save_blend(OUTPUT_DIRECTORY / "Rocks.blend")
    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY)
    for name, collection in collections.items():
        stage.render_model(name, collection, list(collections.values()))


if __name__ == "__main__":
    main()

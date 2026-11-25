import math
import pathlib
import random
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import gameplay_common as common

CRATER_SIDES = 14
ROCK_COUNT = 9
ROCK_RING_RADIUS = 0.82
MAXIMUM_HEIGHT = 0.3
LIP_HEIGHT = 0.2


def build_vent(collection):
    random_source = random.Random(7)
    builder = common.MeshBuilder(["Stone", "StoneDark", "Ice", "IceDeep", "Charcoal", "SnowShade"])

    crater_materials = ["SnowShade", "Stone", "Ice", "IceDeep", "Charcoal"]
    common.add_lathe(
        builder,
        [(1.1, 0.0), (0.88, 0.05), (0.52, LIP_HEIGHT - 0.01), (0.43, LIP_HEIGHT), (0.31, 0.07), (0.0, 0.05)],
        CRATER_SIDES,
        lambda segment_index: crater_materials[segment_index],
        jitter=0.05,
        seed=3,
    )

    for rock_index in range(ROCK_COUNT):
        angle = 2 * math.pi * (rock_index + random_source.uniform(-0.18, 0.18)) / ROCK_COUNT
        radius = ROCK_RING_RADIUS + random_source.uniform(-0.05, 0.05)
        width = random_source.uniform(0.44, 0.62)
        depth = random_source.uniform(0.36, 0.48)
        height = random_source.uniform(0.38, 0.52)
        centre = Vector((math.cos(angle) * radius, math.sin(angle) * radius, 0.035))
        rotation = Matrix.Rotation(angle + math.pi / 2 + random_source.uniform(-0.4, 0.4), 3, "Z")
        material = "StoneDark" if rock_index % 3 == 1 else "Stone"
        faces = common.add_blob(
            builder, centre, (width, depth, height), material,
            seed=100 + rock_index, subdivisions=1, jitter=0.12, rotation=rotation, ground_height=0.0,
        )
        for vertex in {vertex for face in faces for vertex in face.verts}:
            vertex.co.z = min(vertex.co.z, MAXIMUM_HEIGHT - 0.005)

    for vertex in builder.mesh.verts:
        vertex.co.z = min(max(vertex.co.z, 0.0), MAXIMUM_HEIGHT)
    return common.finish_object("GeyserVent", builder, collection)


def main():
    scene = common.start_scene()
    collection = common.create_collection(scene, "GeyserVent")
    build_vent(collection)
    common.add_empty("EruptionPoint", (0.0, 0.0, 0.08), collection)
    bpy.context.view_layer.update()
    common.print_statistics(collection)
    common.export_collection_as_fbx(scene, collection, common.GROUP_DIRECTORY / "GeyserVent.fbx")
    common.save_blend(common.GROUP_DIRECTORY / "GeyserVent.blend")
    common.render_standard_previews(scene, "geyser-vent", target_height=0.1, distance=8.0, front_elevation=22.0)


main()

import math
import pathlib
import random
import sys

from mathutils import Vector

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import nature_common as common

OUTPUT_DIRECTORY = pathlib.Path(__file__).resolve().parent

TOP_HEIGHT = 0.2
SHOULDER_HEIGHT = 0.12
WATERLINE_FLARE = 0.07
UNDERSIDE_DEPTH = 0.15

FLOE_SPECIFICATIONS = {
    "IceFloeSmall": {"across": 1.5, "corner_count": 7, "seed": 5, "stretch": 0.82, "chips": 1, "lumps": 0},
    "IceFloeMedium": {"across": 2.5, "corner_count": 9, "seed": 14, "stretch": 0.74, "chips": 2, "lumps": 1},
    "IceFloeLarge": {"across": 4.0, "corner_count": 12, "seed": 31, "stretch": 0.68, "chips": 3, "lumps": 2},
}


def build_outline(specification, random_source):
    corner_count = specification["corner_count"]
    chipped_corners = set(random_source.sample(range(corner_count), specification["chips"]))
    outline = []
    for corner_index in range(corner_count):
        angle = math.tau * (corner_index + random_source.uniform(-0.28, 0.28)) / corner_count
        radius = random_source.uniform(0.8, 1.0)
        if corner_index in chipped_corners:
            radius *= 0.66
        outline.append(Vector((math.cos(angle) * radius, math.sin(angle) * radius * specification["stretch"], 0.0)))
    turn = common.rotation_about_z(random_source.uniform(0.0, 360.0))
    outline = [turn @ corner for corner in outline]
    widest = max(
        max(corner.x for corner in outline) - min(corner.x for corner in outline),
        max(corner.y for corner in outline) - min(corner.y for corner in outline),
    )
    scale = specification["across"] / widest
    outline = [corner * scale for corner in outline]
    centre_x = (min(corner.x for corner in outline) + max(corner.x for corner in outline)) / 2
    centre_y = (min(corner.y for corner in outline) + max(corner.y for corner in outline)) / 2
    return [corner - Vector((centre_x, centre_y, 0.0)) for corner in outline]


def build_floe(scene, name):
    specification = FLOE_SPECIFICATIONS[name]
    random_source = random.Random(specification["seed"])
    collection = common.create_collection(scene, name)
    builder = common.MeshBuilder(seed=specification["seed"])
    outline = build_outline(specification, random_source)
    corner_count = len(outline)
    edge_inset = min(0.16, specification["across"] * 0.07)

    def ring(inset, height, height_jitter=0.0):
        vertices = []
        for corner in outline:
            inward = -corner.normalized() * inset
            vertices.append(builder.add_vertex(
                corner + inward + Vector((0.0, 0.0, height + random_source.uniform(-height_jitter, height_jitter)))
            ))
        return vertices

    shoulder_ring = ring(0.0, SHOULDER_HEIGHT)
    top_ring = ring(edge_inset, TOP_HEIGHT, 0.012)
    inner_ring = [
        builder.add_vertex(Vector((corner.x * 0.48, corner.y * 0.48, TOP_HEIGHT + random_source.uniform(0.0, 0.05))))
        for corner in outline
    ]
    top_centre = builder.add_vertex((0.0, 0.0, TOP_HEIGHT + 0.03))
    waterline_ring = ring(-WATERLINE_FLARE, 0.0)
    underside_ring = ring(edge_inset * 2.2, -UNDERSIDE_DEPTH)

    for corner_index in range(corner_count):
        next_index = (corner_index + 1) % corner_count
        builder.add_face(
            [shoulder_ring[corner_index], shoulder_ring[next_index], top_ring[next_index], top_ring[corner_index]],
            "Ice",
        )
        builder.add_face(
            [top_ring[corner_index], top_ring[next_index], inner_ring[next_index]],
            "Snow",
        )
        builder.add_face(
            [top_ring[corner_index], inner_ring[next_index], inner_ring[corner_index]],
            "Snow",
        )
        builder.add_face([inner_ring[corner_index], inner_ring[next_index], top_centre], "Snow")
        builder.add_face(
            [waterline_ring[corner_index], waterline_ring[next_index], shoulder_ring[next_index],
             shoulder_ring[corner_index]],
            "IceDeep",
        )
        builder.add_face(
            [underside_ring[corner_index], underside_ring[next_index], waterline_ring[next_index],
             waterline_ring[corner_index]],
            "IceDeep",
        )
    builder.add_face(list(reversed(underside_ring)), "IceDeep")

    for lump_index in range(specification["lumps"]):
        lump_angle = random_source.uniform(0.0, math.tau)
        lump_distance = specification["across"] * random_source.uniform(0.12, 0.24)
        lump_size = specification["across"] * random_source.uniform(0.07, 0.1)
        common.add_blob(
            builder,
            (math.cos(lump_angle) * lump_distance, math.sin(lump_angle) * lump_distance * 0.7, TOP_HEIGHT + lump_size * 0.2),
            (lump_size * 1.3, lump_size, lump_size * 0.6),
            "Snow",
            seed=specification["seed"] * 10 + lump_index,
            subdivisions=1,
            tangent_jitter=0.12,
            radial_jitter=0.1,
        )
    builder.to_object("Floe", collection)
    return collection


def build_all(scene):
    return {name: build_floe(scene, name) for name in FLOE_SPECIFICATIONS}


def main():
    scene = common.start_scene()
    collections = build_all(scene)
    for name, collection in collections.items():
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, OUTPUT_DIRECTORY / f"{name}.fbx")
    common.save_blend(OUTPUT_DIRECTORY / "IceFloes.blend")
    stage = common.PreviewStage(scene, OUTPUT_DIRECTORY)
    for name, collection in collections.items():
        stage.render_model(name, collection, list(collections.values()), ground="water")


if __name__ == "__main__":
    main()

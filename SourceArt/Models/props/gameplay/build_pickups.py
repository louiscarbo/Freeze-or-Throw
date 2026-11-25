import math
import pathlib
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import gameplay_common as common

KNIT_TILE_METRES = 0.2
WOOD_TILE_METRES = 0.6
ITEM_FLOAT_HEIGHT = 0.46
FAMILY_SPACING = 1.25

PICKUP_FILE_NAMES = {
    "PickupGrapplingHook": "grappling-hook",
    "PickupWaterBalloon": "water-balloon",
    "PickupRainbowScarf": "rainbow-scarf",
    "PickupSlingshot": "slingshot",
    "PickupBomb": "bomb",
    "PickupBase": "base",
}


def settle_on_ground(builder, placement=None):
    placement = placement or Matrix.Identity(4)
    for vertex in builder.mesh.verts:
        vertex.co = placement @ vertex.co
    lowest = min(vertex.co.z for vertex in builder.mesh.verts)
    centre_x = (min(vertex.co.x for vertex in builder.mesh.verts) + max(vertex.co.x for vertex in builder.mesh.verts)) / 2
    centre_y = (min(vertex.co.y for vertex in builder.mesh.verts) + max(vertex.co.y for vertex in builder.mesh.verts)) / 2
    for vertex in builder.mesh.verts:
        vertex.co -= Vector((centre_x, centre_y, lowest))


def build_grappling_hook(collection):
    builder = common.MeshBuilder(["Metal", "Rope"])
    shaft_top = 0.56
    common.add_sweep(
        builder, [Vector((0.0, 0.0, 0.03)), Vector((0.0, 0.0, shaft_top))], common.circle_section(0.05, 6), "Metal",
    )
    prong_radius = 0.13
    prong_stations = 6
    for prong_index in range(3):
        prong_angle = math.radians(90.0 + 120.0 * prong_index)
        outward = Vector((math.cos(prong_angle), math.sin(prong_angle), 0.0))
        points = []
        scales = []
        for station_index in range(prong_stations + 1):
            fraction = station_index / prong_stations
            sweep_angle = math.radians(205.0) * fraction
            points.append(
                outward * (prong_radius - prong_radius * math.cos(sweep_angle))
                + Vector((0.0, 0.0, shaft_top - 0.02 + prong_radius * math.sin(sweep_angle)))
            )
            scales.append(1.0 - 0.7 * fraction)
        common.add_sweep(builder, points, common.circle_section(0.05, 5), "Metal", scales=scales, cap_start=False)

    coil_turns = 2.3
    stations_per_turn = 9
    coil_points = []
    for station_index in range(int(coil_turns * stations_per_turn) + 1):
        angle = 2 * math.pi * station_index / stations_per_turn
        coil_points.append(Vector((
            math.cos(angle) * 0.2,
            math.sin(angle) * 0.2,
            0.05 + 0.085 * station_index / stations_per_turn,
        )))
    common.add_sweep(builder, coil_points, common.circle_section(0.048, 5), "Rope")
    settle_on_ground(builder, Matrix.Rotation(math.radians(-14.0), 4, "X"))
    return common.finish_object("GrapplingHook", builder, collection)


def build_water_balloon(collection):
    builder = common.MeshBuilder(["BalloonAqua", "Snow"])
    side_count = 10
    profile = [
        (0.0, 0.0), (0.17, 0.02), (0.28, 0.12), (0.31, 0.27), (0.285, 0.42),
        (0.195, 0.545), (0.085, 0.625), (0.045, 0.65), (0.075, 0.675), (0.065, 0.7), (0.0, 0.69),
    ]
    rings = common.add_lathe(builder, profile, side_count, "BalloonAqua", jitter=0.035, seed=4)
    highlight_side = 6
    corners = [
        rings[3][highlight_side].co, rings[3][highlight_side + 1].co,
        rings[4][highlight_side + 1].co, rings[4][highlight_side].co,
    ]
    centre = sum(corners, Vector()) / 4
    outward = (corners[1] - corners[0]).cross(corners[3] - corners[0]).normalized()
    builder.add_face(
        tuple(builder.mesh.verts.new(centre + (corner - centre) * 0.5 + outward * 0.008) for corner in corners),
        "Snow",
    )
    settle_on_ground(builder, Matrix.Rotation(math.radians(8.0), 4, "Y"))
    return common.finish_object("WaterBalloon", builder, collection)


def build_rainbow_scarf(collection):
    stripe_materials = ["ScarfRed", "ScarfYellow", "ScarfGreen", "ScarfBlue"]
    builder = common.MeshBuilder(stripe_materials)
    band_thickness = 0.07
    band_width = 0.26
    inner_radius = 0.045
    outer_radius = 0.3
    radius_gain_per_radian = (band_thickness + 0.012) / (2 * math.pi)
    station_spacing = 0.06
    stations_per_stripe = 3
    points = []
    angle = 0.0
    radius = inner_radius
    while radius <= outer_radius:
        points.append(Vector((math.cos(angle) * radius, math.sin(angle) * radius, 0.0)))
        angle += station_spacing / radius
        radius = inner_radius + radius_gain_per_radian * angle
    common.add_sweep(
        builder, points, common.rectangle_section(band_thickness, band_width),
        lambda station_index, side_index: stripe_materials[(station_index // stations_per_stripe) % len(stripe_materials)],
        up=Vector((0.0, 0.0, 1.0)), metres_per_tile=KNIT_TILE_METRES,
    )
    settle_on_ground(builder, Matrix.Rotation(math.radians(38.0), 4, "X"))
    return common.finish_object("RainbowScarf", builder, collection)


def build_slingshot(collection):
    builder = common.MeshBuilder(["PropWood", "Carrot", "Charcoal"])
    common.add_sweep(
        builder, [Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, 0.2)), Vector((0.0, 0.0, 0.34))],
        common.circle_section(0.055, 6), "PropWood", scales=[1.0, 0.95, 1.0], metres_per_tile=WOOD_TILE_METRES,
    )
    fork_tips = []
    for side_sign in (-1.0, 1.0):
        points = [
            Vector((0.0, 0.0, 0.3)),
            Vector((side_sign * 0.11, 0.0, 0.39)),
            Vector((side_sign * 0.2, 0.0, 0.53)),
            Vector((side_sign * 0.22, 0.0, 0.7)),
        ]
        common.add_sweep(
            builder, points, common.circle_section(0.052, 6), "PropWood",
            scales=[1.0, 0.95, 0.85, 0.78], metres_per_tile=WOOD_TILE_METRES, cap_start=False,
        )
        fork_tips.append(points[-1] + Vector((0.0, 0.0, -0.05)))
    pouch_centre = Vector((0.0, 0.2, 0.5))
    band_points = [
        fork_tips[0],
        fork_tips[0].lerp(pouch_centre, 0.55) + Vector((0.0, 0.03, -0.01)),
        pouch_centre,
        fork_tips[1].lerp(pouch_centre, 0.55) + Vector((0.0, 0.03, -0.01)),
        fork_tips[1],
    ]
    common.add_sweep(builder, band_points, common.circle_section(0.02, 4), "Carrot")
    common.add_blob(builder, pouch_centre, (0.13, 0.06, 0.1), "Charcoal", seed=2, subdivisions=1, jitter=0.05)
    settle_on_ground(builder, Matrix.Rotation(math.radians(-16.0), 4, "X"))
    return common.finish_object("Slingshot", builder, collection)


def build_bomb(collection):
    builder = common.MeshBuilder(["Charcoal", "Metal", "Rope", "Flame"])
    body_radius = 0.27
    body_centre = Vector((0.0, 0.0, body_radius))
    common.add_blob(builder, body_centre, (body_radius * 2,) * 3, "Charcoal", seed=9, subdivisions=2, jitter=0.03)
    cap_placement = Matrix.Translation(body_centre) @ Matrix.Rotation(math.radians(24.0), 4, "Y")
    common.add_lathe(
        builder, [(0.09, body_radius - 0.05), (0.09, body_radius + 0.045), (0.0, body_radius + 0.045)],
        8, "Metal", placement=cap_placement,
    )
    fuse_points = [
        cap_placement @ Vector(point)
        for point in (
            (0.0, 0.0, body_radius + 0.03),
            (0.01, 0.0, body_radius + 0.1),
            (0.06, 0.0, body_radius + 0.16),
            (0.13, 0.0, body_radius + 0.18),
        )
    ]
    common.add_sweep(builder, fuse_points, common.circle_section(0.026, 5), "Rope")
    common.add_blob(builder, fuse_points[-1], (0.12, 0.12, 0.12), "Flame", seed=3, subdivisions=1, jitter=0.3)
    settle_on_ground(builder)
    return common.finish_object("Bomb", builder, collection)


def build_base(collection):
    builder = common.MeshBuilder(["PropWoodDark", "Snow"])
    common.add_lathe(
        builder, [(0.4, 0.0), (0.41, 0.2)], 10, "PropWoodDark",
        jitter=0.015, seed=6, metres_per_tile=WOOD_TILE_METRES, tiles_around=2,
    )
    common.add_lathe(
        builder, [(0.36, 0.19), (0.45, 0.19), (0.46, 0.24), (0.38, 0.3), (0.15, 0.31), (0.0, 0.295)],
        10, "Snow", jitter=0.035, seed=7,
    )
    return common.finish_object("PickupBase", builder, collection)


def set_render_visibility(scene_objects, is_visible):
    for scene_object in scene_objects:
        scene_object.hide_render = not is_visible


def render_previews(scene, pickup_objects):
    all_objects = list(pickup_objects.values())
    camera = common.build_preview_stage(scene)
    for collection_name, pickup_object in pickup_objects.items():
        set_render_visibility(all_objects, False)
        set_render_visibility([pickup_object], True)
        file_name = PICKUP_FILE_NAMES[collection_name]
        height = max((pickup_object.matrix_world @ vertex.co).z for vertex in pickup_object.data.vertices)
        target = Vector((0.0, 0.0, height / 2))
        common.render_shot(scene, camera, common.GROUP_DIRECTORY / f"preview-pickup-{file_name}-front.png", target, 22.0, 14.0, 3.6)
        common.render_shot(scene, camera, common.GROUP_DIRECTORY / f"preview-pickup-{file_name}-game.png", target, 0.0, 50.0, 3.6)

    set_render_visibility(all_objects, False)
    shot_collection = common.create_collection(scene, "FamilyShot")
    item_names = [name for name in pickup_objects if name != "PickupBase"]
    for item_index, collection_name in enumerate(item_names):
        offset = Vector(((item_index - (len(item_names) - 1) / 2) * FAMILY_SPACING, 0.0, 0.0))
        common.place_copies([pickup_objects["PickupBase"]], shot_collection, offset)
        common.place_copies(
            [pickup_objects[collection_name]], shot_collection, offset + Vector((0.0, 0.0, ITEM_FLOAT_HEIGHT)),
        )
    scene.render.resolution_x = 1800
    scene.render.resolution_y = 800
    target = Vector((0.0, 0.0, 0.55))
    common.render_shot(scene, camera, common.GROUP_DIRECTORY / "preview-pickups-front.png", target, 12.0, 14.0, 15.5)
    common.render_shot(scene, camera, common.GROUP_DIRECTORY / "preview-pickups-game.png", target, 0.0, 50.0, 15.5)


def main():
    scene = common.start_scene()
    builders = {
        "PickupGrapplingHook": build_grappling_hook,
        "PickupWaterBalloon": build_water_balloon,
        "PickupRainbowScarf": build_rainbow_scarf,
        "PickupSlingshot": build_slingshot,
        "PickupBomb": build_bomb,
        "PickupBase": build_base,
    }
    pickup_objects = {}
    for collection_name, build in builders.items():
        collection = common.create_collection(scene, collection_name)
        pickup_objects[collection_name] = build(collection)
    bpy.context.view_layer.update()
    for collection_name in builders:
        collection = bpy.data.collections[collection_name]
        common.print_statistics(collection)
        common.export_collection_as_fbx(scene, collection, common.GROUP_DIRECTORY / f"{collection_name}.fbx")
    common.save_blend(common.GROUP_DIRECTORY / "Pickups.blend")
    render_previews(scene, pickup_objects)


main()

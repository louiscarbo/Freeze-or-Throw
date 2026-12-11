import math
import pathlib
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

GROUP_DIRECTORY = pathlib.Path(__file__).resolve().parent
MODELS_DIRECTORY = GROUP_DIRECTORY.parent.parent
TEXTURE_DIRECTORY = MODELS_DIRECTORY / "textures"

PLAYER_IMPORT_SCALE = 1.6
KNIT_NORMAL_STRENGTH = 1.0
GROUND_COLOUR = "#CFE3EC"

PLAIN = "plain"
WOOD = "wood"
KNIT = "knit"
EMISSIVE = "emissive"

MATERIAL_SPECIFICATIONS = {
    "PropWood": ("#9A6B45", 0.8, WOOD),
    "PropWoodDark": ("#6B452C", 0.8, WOOD),
    "Snow": ("#F4F7FA", 0.6, PLAIN),
    "SnowShade": ("#D6E6EF", 0.7, PLAIN),
    "Stone": ("#8E959C", 0.85, PLAIN),
    "StoneDark": ("#5E646B", 0.85, PLAIN),
    "Ice": ("#BEE5F0", 0.3, PLAIN),
    "IceDeep": ("#7FC4DC", 0.3, PLAIN),
    "WaterDark": ("#1B4A6B", 0.35, PLAIN),
    "KnitNeutral": ("#EDE3CF", 0.8, KNIT),
    "Charcoal": ("#2E2A28", 0.8, PLAIN),
    "Metal": ("#A9B2BA", 0.5, PLAIN),
    "Rope": ("#C9A66B", 0.9, PLAIN),
    "Flame": ("#FF8A1F", 0.6, EMISSIVE),
    "FlameCore": ("#FFD66B", 0.6, EMISSIVE),
    "Carrot": ("#F08A2C", 0.8, PLAIN),
    "BalloonAqua": ("#1FA9B8", 0.25, PLAIN),
    "ScarfRed": ("#C9463D", 0.8, KNIT),
    "ScarfBlue": ("#3E5BA9", 0.8, KNIT),
    "ScarfGreen": ("#4E9A5B", 0.8, KNIT),
    "ScarfYellow": ("#E8B63A", 0.8, KNIT),
}
EMISSION_STRENGTH = 1.0


def linear_channel_from_srgb(channel):
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def linear_colour_from_hex(hex_colour):
    channels = [int(hex_colour[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    return tuple(linear_channel_from_srgb(channel) for channel in channels) + (1.0,)


def create_plain_material(name, hex_colour, roughness):
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    node_tree = material.node_tree
    node_tree.nodes.clear()
    shader_node = node_tree.nodes.new("ShaderNodeBsdfPrincipled")
    output_node = node_tree.nodes.new("ShaderNodeOutputMaterial")
    output_node.location = (300, 0)
    node_tree.links.new(shader_node.outputs["BSDF"], output_node.inputs["Surface"])
    colour = linear_colour_from_hex(hex_colour)
    shader_node.inputs["Base Color"].default_value = colour
    shader_node.inputs["Roughness"].default_value = roughness
    material.diffuse_color = colour
    material.roughness = roughness
    material.use_backface_culling = True
    return material


def shader_node_of(material):
    return next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")


def load_texture(file_name, is_colour):
    image = bpy.data.images.load(str(TEXTURE_DIRECTORY / file_name), check_existing=True)
    if not is_colour:
        image.colorspace_settings.name = "Non-Color"
    return image


def link_tinted_texture(material, file_name, hex_colour):
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    tint_node = nodes.new("ShaderNodeRGB")
    tint_node.name = "Tint"
    tint_node.label = "Tint"
    tint_node.outputs[0].default_value = linear_colour_from_hex(hex_colour)
    albedo_node = nodes.new("ShaderNodeTexImage")
    albedo_node.image = load_texture(file_name, is_colour=True)
    multiply_node = nodes.new("ShaderNodeMix")
    multiply_node.data_type = "RGBA"
    multiply_node.blend_type = "MULTIPLY"
    factor_input = next(
        socket for socket in multiply_node.inputs if socket.name == "Factor" and socket.type == "VALUE"
    )
    factor_input.default_value = 1.0
    colour_inputs = [socket for socket in multiply_node.inputs if socket.type == "RGBA"]
    links.new(albedo_node.outputs["Color"], colour_inputs[0])
    links.new(tint_node.outputs[0], colour_inputs[1])
    multiplied_output = next(socket for socket in multiply_node.outputs if socket.type == "RGBA")
    links.new(multiplied_output, shader_node_of(material).inputs["Base Color"])


def create_wood_material(name, hex_colour, roughness):
    material = create_plain_material(name, hex_colour, roughness)
    link_tinted_texture(material, "wood-albedo.png", hex_colour)
    return material


def create_knit_material(name, hex_colour, roughness):
    material = create_plain_material(name, hex_colour, roughness)
    link_tinted_texture(material, "knit-albedo.png", hex_colour)
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    normal_image_node = nodes.new("ShaderNodeTexImage")
    normal_image_node.image = load_texture("knit-normal.png", is_colour=False)
    normal_map_node = nodes.new("ShaderNodeNormalMap")
    normal_map_node.inputs["Strength"].default_value = KNIT_NORMAL_STRENGTH
    links.new(normal_image_node.outputs["Color"], normal_map_node.inputs["Color"])
    links.new(normal_map_node.outputs["Normal"], shader_node_of(material).inputs["Normal"])
    return material


def create_emissive_material(name, hex_colour, roughness):
    material = create_plain_material(name, hex_colour, roughness)
    shader_node = shader_node_of(material)
    shader_node.inputs["Emission Color"].default_value = linear_colour_from_hex(hex_colour)
    shader_node.inputs["Emission Strength"].default_value = EMISSION_STRENGTH
    return material


MATERIAL_FACTORIES = {
    PLAIN: create_plain_material,
    WOOD: create_wood_material,
    KNIT: create_knit_material,
    EMISSIVE: create_emissive_material,
}


def material_named(name):
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    hex_colour, roughness, kind = MATERIAL_SPECIFICATIONS[name]
    return MATERIAL_FACTORIES[kind](name, hex_colour, roughness)


class MeshBuilder:
    def __init__(self, material_names):
        self.mesh = bmesh.new()
        self.material_names = list(material_names)
        self.uv_layer = self.mesh.loops.layers.uv.verify()

    def add_face(self, vertices, material_name, texture_coordinates=None):
        face = self.mesh.faces.new(vertices)
        face.material_index = self.material_names.index(material_name)
        face.smooth = False
        if texture_coordinates is not None:
            for loop, texture_coordinate in zip(face.loops, texture_coordinates):
                loop[self.uv_layer].uv = texture_coordinate
        return face


def pick(material, *arguments):
    return material(*arguments) if callable(material) else material


def add_lathe(
    builder,
    profile,
    side_count,
    material,
    placement=None,
    jitter=0.0,
    seed=0,
    metres_per_tile=1.0,
    tiles_around=1,
):
    placement = placement or Matrix.Identity(4)
    random_source = random.Random(seed)
    rings = []
    for radius, height in profile:
        if radius <= 1e-6:
            rings.append([builder.mesh.verts.new(placement @ Vector((0.0, 0.0, height)))])
            continue
        ring = []
        for side_index in range(side_count):
            angle = 2 * math.pi * side_index / side_count
            jittered_radius = radius * (1.0 + random_source.uniform(-jitter, jitter))
            jittered_height = height + radius * random_source.uniform(-jitter, jitter) * 0.5
            ring.append(builder.mesh.verts.new(
                placement @ Vector((math.cos(angle) * jittered_radius, math.sin(angle) * jittered_radius, jittered_height))
            ))
        rings.append(ring)

    along = [0.0]
    for (lower_radius, lower_height), (upper_radius, upper_height) in zip(profile, profile[1:]):
        along.append(along[-1] + math.hypot(upper_radius - lower_radius, upper_height - lower_height) / metres_per_tile)

    for segment_index in range(len(profile) - 1):
        lower_ring = rings[segment_index]
        upper_ring = rings[segment_index + 1]
        if len(lower_ring) == 1 and len(upper_ring) == 1:
            continue
        segment_material = pick(material, segment_index)
        lower_along = along[segment_index]
        upper_along = along[segment_index + 1]
        for side_index in range(side_count):
            next_side = (side_index + 1) % side_count
            start_around = tiles_around * side_index / side_count
            end_around = tiles_around * (side_index + 1) / side_count
            if len(lower_ring) == 1:
                builder.add_face(
                    (lower_ring[0], upper_ring[next_side], upper_ring[side_index]),
                    segment_material,
                    ((0.5 * (start_around + end_around), lower_along), (end_around, upper_along), (start_around, upper_along)),
                )
            elif len(upper_ring) == 1:
                builder.add_face(
                    (lower_ring[side_index], lower_ring[next_side], upper_ring[0]),
                    segment_material,
                    ((start_around, lower_along), (end_around, lower_along), (0.5 * (start_around + end_around), upper_along)),
                )
            else:
                builder.add_face(
                    (lower_ring[side_index], lower_ring[next_side], upper_ring[next_side], upper_ring[side_index]),
                    segment_material,
                    (
                        (start_around, lower_along),
                        (end_around, lower_along),
                        (end_around, upper_along),
                        (start_around, upper_along),
                    ),
                )
    return rings


def circle_section(radius, side_count):
    return [
        (math.cos(2 * math.pi * side_index / side_count) * radius, math.sin(2 * math.pi * side_index / side_count) * radius)
        for side_index in range(side_count)
    ]


def rectangle_section(width, height):
    return [(-width / 2, -height / 2), (width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2)]


def sweep_frames(points, up):
    directions = []
    for point_index in range(len(points)):
        previous_point = points[max(point_index - 1, 0)]
        next_point = points[min(point_index + 1, len(points) - 1)]
        directions.append((next_point - previous_point).normalized())
    frames = []
    if up is not None:
        for direction in directions:
            binormal = (up - direction * up.dot(direction)).normalized()
            frames.append((binormal.cross(direction).normalized(), binormal, direction))
        return frames
    seed_axis = Vector((0.0, 0.0, 1.0)) if abs(directions[0].z) < 0.9 else Vector((1.0, 0.0, 0.0))
    normal = (seed_axis - directions[0] * seed_axis.dot(directions[0])).normalized()
    previous_direction = directions[0]
    for direction in directions:
        normal = previous_direction.rotation_difference(direction) @ normal
        normal = (normal - direction * normal.dot(direction)).normalized()
        frames.append((normal, direction.cross(normal).normalized(), direction))
        previous_direction = direction
    return frames


def add_sweep(
    builder,
    points,
    section,
    material,
    up=None,
    scales=None,
    metres_per_tile=1.0,
    cap_start=True,
    cap_end=True,
    grain_along_path=True,
    texture_projection=None,
):
    points = [Vector(point) for point in points]
    frames = sweep_frames(points, up)
    scales = scales or [(1.0, 1.0)] * len(points)
    scales = [(scale, scale) if isinstance(scale, (int, float)) else scale for scale in scales]
    side_count = len(section)

    rings = []
    for point, (normal, binormal, direction), (normal_scale, binormal_scale) in zip(points, frames, scales):
        rings.append([
            builder.mesh.verts.new(point + normal * across * normal_scale + binormal * upward * binormal_scale)
            for across, upward in section
        ])

    around = [0.0]
    for side_index in range(side_count):
        start = Vector(section[side_index])
        end = Vector(section[(side_index + 1) % side_count])
        around.append(around[-1] + (end - start).length / metres_per_tile)
    along = [0.0]
    for start_point, end_point in zip(points, points[1:]):
        along.append(along[-1] + (end_point - start_point).length / metres_per_tile)

    for station_index in range(len(points) - 1):
        for side_index in range(side_count):
            next_side = (side_index + 1) % side_count
            corners = (
                (around[side_index], along[station_index]),
                (around[side_index + 1], along[station_index]),
                (around[side_index + 1], along[station_index + 1]),
                (around[side_index], along[station_index + 1]),
            )
            face_vertices = (
                rings[station_index][side_index],
                rings[station_index][next_side],
                rings[station_index + 1][next_side],
                rings[station_index + 1][side_index],
            )
            if texture_projection is not None:
                texture_coordinates = tuple(texture_projection(vertex.co) for vertex in face_vertices)
            elif grain_along_path:
                texture_coordinates = corners
            else:
                texture_coordinates = tuple((v, u) for u, v in corners)
            builder.add_face(face_vertices, pick(material, station_index, side_index), texture_coordinates)

    section_coordinates = [(across / metres_per_tile, upward / metres_per_tile) for across, upward in section]
    for is_wanted, ring, ring_coordinates, station_index in (
        (cap_start, tuple(reversed(rings[0])), tuple(reversed(section_coordinates)), 0),
        (cap_end, tuple(rings[-1]), tuple(section_coordinates), len(points) - 2),
    ):
        if not is_wanted:
            continue
        if texture_projection is not None:
            ring_coordinates = tuple(texture_projection(vertex.co) for vertex in ring)
        builder.add_face(ring, pick(material, station_index, 0), ring_coordinates)
    return rings


def add_blob(
    builder,
    centre,
    diameters,
    material,
    seed=0,
    subdivisions=2,
    jitter=0.07,
    rotation=None,
    ground_height=None,
):
    random_source = random.Random(seed)
    created = bmesh.ops.create_icosphere(builder.mesh, subdivisions=subdivisions, radius=1.0)
    vertices = created["verts"]
    rotation = rotation or Matrix.Identity(3)
    half_sizes = Vector(diameters) / 2
    for vertex in vertices:
        direction = vertex.co.normalized()
        tangent_offset = Vector((
            random_source.uniform(-1.0, 1.0),
            random_source.uniform(-1.0, 1.0),
            random_source.uniform(-1.0, 1.0),
        ))
        tangent_offset -= direction * tangent_offset.dot(direction)
        direction = (direction + tangent_offset * jitter).normalized()
        direction *= 1.0 - random_source.random() * jitter
        local_position = Vector((direction.x * half_sizes.x, direction.y * half_sizes.y, direction.z * half_sizes.z))
        vertex.co = Vector(centre) + rotation @ local_position
    faces = {face for vertex in vertices for face in vertex.link_faces}
    if ground_height is not None:
        for vertex in vertices:
            if vertex.co.z < ground_height:
                vertex.co.z = ground_height
        buried_faces = [
            face for face in faces if all(vertex.co.z <= ground_height + 1e-6 for vertex in face.verts)
        ]
        faces -= set(buried_faces)
        bmesh.ops.delete(builder.mesh, geom=buried_faces, context="FACES")
    for face in faces:
        face.smooth = False
        face.normal_update()
        face.material_index = builder.material_names.index(pick(material, face))
    return faces


def add_prism(builder, top_outline, bottom_outline, top_material, side_material, add_bottom=False):
    top_vertices = [builder.mesh.verts.new(point) for point in top_outline]
    bottom_vertices = [builder.mesh.verts.new(point) for point in bottom_outline]
    corner_count = len(top_vertices)
    builder.add_face(tuple(top_vertices), top_material)
    for corner_index in range(corner_count):
        next_corner = (corner_index + 1) % corner_count
        builder.add_face(
            (
                bottom_vertices[corner_index],
                bottom_vertices[next_corner],
                top_vertices[next_corner],
                top_vertices[corner_index],
            ),
            side_material,
        )
    if add_bottom:
        builder.add_face(tuple(reversed(bottom_vertices)), side_material)


def finish_object(name, builder, collection, origin=(0.0, 0.0, 0.0)):
    origin = Vector(origin)
    for vertex in builder.mesh.verts:
        vertex.co -= origin
    for face in builder.mesh.faces:
        face.smooth = False
    mesh_data = bpy.data.meshes.new(name)
    builder.mesh.to_mesh(mesh_data)
    builder.mesh.free()
    for material_name in builder.material_names:
        mesh_data.materials.append(material_named(material_name))
    scene_object = bpy.data.objects.new(name, mesh_data)
    scene_object.location = origin
    collection.objects.link(scene_object)
    return scene_object


def add_empty(name, location, collection, display_size=0.1):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = "PLAIN_AXES"
    empty.empty_display_size = display_size
    empty.location = location
    collection.objects.link(empty)
    return empty


def create_collection(scene, name):
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    return collection


def start_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def export_objects_as_fbx(scene, objects, file_path):
    for scene_object in scene.objects:
        scene_object.select_set(False)
    for scene_object in objects:
        scene_object.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.fbx(
        filepath=str(file_path),
        use_selection=True,
        object_types={"MESH", "EMPTY"},
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_UNITS",
        bake_space_transform=True,
        mesh_smooth_type="FACE",
        bake_anim=False,
        add_leaf_bones=False,
    )


def export_collection_as_fbx(scene, collection, file_path):
    export_objects_as_fbx(scene, list(collection.objects), file_path)


def unevaluated_world_matrix(scene_object):
    if scene_object.parent is None:
        return scene_object.matrix_basis.copy()
    return unevaluated_world_matrix(scene_object.parent) @ scene_object.matrix_parent_inverse @ scene_object.matrix_basis


def place_copies(objects, collection, offset, uniform_scale=1.0, rotation_degrees=0.0):
    placement = (
        Matrix.Translation(offset)
        @ Matrix.Rotation(math.radians(rotation_degrees), 4, "Z")
        @ Matrix.Scale(uniform_scale, 4)
    )
    copies = []
    for source_object in objects:
        if source_object.type != "MESH":
            continue
        placed_copy = source_object.copy()
        placed_copy.hide_render = False
        placed_copy.parent = None
        placed_copy.matrix_world = placement @ unevaluated_world_matrix(source_object)
        collection.objects.link(placed_copy)
        copies.append(placed_copy)
    return copies


def print_statistics(collection):
    total_triangles = 0
    minimum_corner = Vector((math.inf, math.inf, math.inf))
    maximum_corner = Vector((-math.inf, -math.inf, -math.inf))
    for scene_object in collection.objects:
        if scene_object.type != "MESH":
            print(f"STATS {collection.name}/{scene_object.name}: empty at {tuple(round(value, 3) for value in scene_object.location)}")
            continue
        scene_object.data.calc_loop_triangles()
        triangle_count = len(scene_object.data.loop_triangles)
        total_triangles += triangle_count
        for vertex in scene_object.data.vertices:
            world_position = scene_object.matrix_world @ vertex.co
            for axis in range(3):
                minimum_corner[axis] = min(minimum_corner[axis], world_position[axis])
                maximum_corner[axis] = max(maximum_corner[axis], world_position[axis])
        material_names = ", ".join(material.name for material in scene_object.data.materials)
        print(f"STATS {collection.name}/{scene_object.name}: {triangle_count} triangles, materials {material_names}")
    size = maximum_corner - minimum_corner
    print(f"STATS {collection.name} total: {total_triangles} triangles, "
          f"size x={size.x:.3f} y={size.y:.3f} z={size.z:.3f}, "
          f"lowest z={minimum_corner.z:.3f}, highest z={maximum_corner.z:.3f}")


def save_blend(file_path):
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(file_path))
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()


def direction_from_angles(azimuth_degrees, elevation_degrees):
    azimuth = math.radians(azimuth_degrees)
    elevation = math.radians(elevation_degrees)
    return Vector((
        math.sin(azimuth) * math.cos(elevation),
        -math.cos(azimuth) * math.cos(elevation),
        math.sin(elevation),
    ))


def aim_object(scene_object, location, target):
    scene_object.location = location
    scene_object.rotation_euler = (target - location).to_track_quat("-Z", "Y").to_euler()


def build_preview_stage(scene, width=1000, height=1000):
    stage_collection = create_collection(scene, "PreviewStage")

    ground_mesh = bmesh.new()
    ground_extent = 60.0
    ground_mesh.faces.new([
        ground_mesh.verts.new((-ground_extent, -ground_extent, 0.0)),
        ground_mesh.verts.new((ground_extent, -ground_extent, 0.0)),
        ground_mesh.verts.new((ground_extent, ground_extent, 0.0)),
        ground_mesh.verts.new((-ground_extent, ground_extent, 0.0)),
    ])
    ground_data = bpy.data.meshes.new("PreviewGround")
    ground_mesh.to_mesh(ground_data)
    ground_mesh.free()
    ground_data.materials.append(create_plain_material("PreviewGround", GROUND_COLOUR, 0.9))
    stage_collection.objects.link(bpy.data.objects.new("PreviewGround", ground_data))

    key_light_data = bpy.data.lights.new("PreviewKeyLight", "SUN")
    key_light_data.energy = 1.85
    key_light_data.angle = math.radians(14.0)
    key_light_data.color = (1.0, 0.97, 0.92)
    key_light = bpy.data.objects.new("PreviewKeyLight", key_light_data)
    stage_collection.objects.link(key_light)
    aim_object(key_light, Vector((-3.2, -4.0, 6.0)), Vector((0.0, 0.0, 0.0)))

    fill_light_data = bpy.data.lights.new("PreviewFillLight", "SUN")
    fill_light_data.energy = 0.55
    fill_light_data.angle = math.radians(40.0)
    fill_light_data.color = (0.9, 0.94, 1.0)
    fill_light_data.use_shadow = False
    fill_light = bpy.data.objects.new("PreviewFillLight", fill_light_data)
    stage_collection.objects.link(fill_light)
    aim_object(fill_light, Vector((5.0, -3.0, 2.5)), Vector((0.0, 0.0, 0.5)))

    world = bpy.data.worlds.new("PreviewWorld")
    if world.node_tree is None:
        world.use_nodes = True
    background_node = next(node for node in world.node_tree.nodes if node.type == "BACKGROUND")
    background_node.inputs["Color"].default_value = linear_colour_from_hex(GROUND_COLOUR)
    background_node.inputs["Strength"].default_value = 0.5
    scene.world = world

    camera_data = bpy.data.cameras.new("PreviewCamera")
    camera_data.lens = 85.0
    camera_data.clip_end = 300.0
    camera = bpy.data.objects.new("PreviewCamera", camera_data)
    stage_collection.objects.link(camera)
    scene.camera = camera

    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    for setting_name, setting_value in (("taa_render_samples", 64), ("use_shadows", True), ("use_raytracing", True)):
        if hasattr(scene.eevee, setting_name):
            setattr(scene.eevee, setting_name, setting_value)
    return camera


def render_shot(scene, camera, file_path, target, azimuth_degrees, elevation_degrees, distance):
    aim_object(camera, Vector(target) + direction_from_angles(azimuth_degrees, elevation_degrees) * distance, Vector(target))
    scene.render.filepath = str(file_path)
    bpy.ops.render.render(write_still=True)


def render_standard_previews(scene, name, target_height, distance, front_azimuth=22.0, front_elevation=14.0):
    camera = build_preview_stage(scene)
    target = Vector((0.0, 0.0, target_height))
    render_shot(scene, camera, GROUP_DIRECTORY / f"preview-{name}-front.png", target, front_azimuth, front_elevation, distance)
    render_shot(scene, camera, GROUP_DIRECTORY / f"preview-{name}-game.png", target, 0.0, 50.0, distance)
    return camera

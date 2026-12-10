import itertools
import math
import pathlib
import random

import bmesh
import bpy
import numpy
from mathutils import Matrix, Vector

GROUP_DIRECTORY = pathlib.Path(__file__).resolve().parent
MODELS_DIRECTORY = GROUP_DIRECTORY.parent.parent
TEXTURE_DIRECTORY = MODELS_DIRECTORY / "textures"

WOOD_TILE_METRES = 1.2
PLAYER_IMPORT_SCALE = 1.6
FULL_SNOWBALL_DIAMETER = 1.28

PALETTE = {
    "PropWood": ("#9A6B45", 0.8, "wood"),
    "PropWoodDark": ("#6B452C", 0.8, "wood"),
    "Snow": ("#F4F7FA", 0.6, "plain"),
    "SnowShade": ("#D6E6EF", 0.7, "plain"),
    "Stone": ("#8E959C", 0.85, "plain"),
    "StoneDark": ("#5E646B", 0.85, "plain"),
    "Ice": ("#BEE5F0", 0.25, "plain"),
    "IceDeep": ("#7FC4DC", 0.3, "plain"),
    "WaterDark": ("#1B4A6B", 0.4, "plain"),
    "Charcoal": ("#2E2A28", 0.8, "plain"),
    "Metal": ("#A9B2BA", 0.45, "plain"),
    "Rope": ("#C9A66B", 0.9, "plain"),
    "Carrot": ("#F08A2C", 0.8, "plain"),
}

SNOW_GROUND_HEX = "#CFE3EC"
WATER_GROUND_HEX = "#296B94"

PREVIEW_LENS = 85.0
PREVIEW_SENSOR_WIDTH = 36.0


def linear_channel_from_srgb(channel):
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def srgb_channel_from_linear(channel):
    if channel <= 0.0031308:
        return channel * 12.92
    return 1.055 * channel ** (1 / 2.4) - 0.055


def linear_colour_from_hex(hex_colour):
    channels = [int(hex_colour[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    return tuple(linear_channel_from_srgb(channel) for channel in channels) + (1.0,)


def hex_from_linear_colour(colour):
    return "#" + "".join(
        f"{round(min(1.0, max(0.0, srgb_channel_from_linear(channel))) * 255):02X}" for channel in colour[:3]
    )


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
    return material


def load_texture(file_name, is_colour):
    image = bpy.data.images.load(str(TEXTURE_DIRECTORY / file_name), check_existing=True)
    if not is_colour:
        image.colorspace_settings.name = "Non-Color"
    return image


def mean_linear_colour_of_image(image):
    pixels = numpy.array(image.pixels[:], dtype=numpy.float64).reshape(-1, 4)
    mean_srgb = pixels[:, :3].mean(axis=0)
    return [linear_channel_from_srgb(channel) for channel in mean_srgb]


def create_wood_material(name, hex_colour, roughness):
    material = create_plain_material(name, hex_colour, roughness)
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader_node = next(node for node in nodes if node.type == "BSDF_PRINCIPLED")

    albedo_node = nodes.new("ShaderNodeTexImage")
    albedo_node.image = load_texture("wood-albedo.png", is_colour=True)
    albedo_mean = mean_linear_colour_of_image(albedo_node.image)
    target_colour = linear_colour_from_hex(hex_colour)
    tint = tuple(min(1.0, target_colour[index] / albedo_mean[index]) for index in range(3)) + (1.0,)
    print(f"MATERIAL {name}: target {hex_colour}, tint over wood-albedo.png {hex_from_linear_colour(tint)}")

    multiply_node = nodes.new("ShaderNodeMix")
    multiply_node.data_type = "RGBA"
    multiply_node.blend_type = "MULTIPLY"
    factor_input = next(
        socket for socket in multiply_node.inputs if socket.name == "Factor" and socket.type == "VALUE"
    )
    factor_input.default_value = 1.0
    colour_inputs = [socket for socket in multiply_node.inputs if socket.type == "RGBA"]
    links.new(albedo_node.outputs["Color"], colour_inputs[0])
    colour_inputs[1].default_value = tint
    multiplied_output = next(socket for socket in multiply_node.outputs if socket.type == "RGBA")
    links.new(multiplied_output, shader_node.inputs["Base Color"])
    return material


def get_material(name):
    existing_material = bpy.data.materials.get(name)
    if existing_material is not None:
        return existing_material
    hex_colour, roughness, kind = PALETTE[name]
    if kind == "wood":
        return create_wood_material(name, hex_colour, roughness)
    return create_plain_material(name, hex_colour, roughness)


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


class MeshBuilder:
    def __init__(self, seed):
        self.mesh = bmesh.new()
        self.uv_layer = self.mesh.loops.layers.uv.verify()
        self.material_names = []
        self.random_source = random.Random(seed)

    def material_index(self, material_name):
        if material_name not in self.material_names:
            self.material_names.append(material_name)
        return self.material_names.index(material_name)

    def add_vertex(self, position):
        return self.mesh.verts.new(position)

    def add_face(self, vertices, material_name, texture_coordinates=None):
        face = self.mesh.faces.new(vertices)
        face.material_index = self.material_index(material_name)
        if texture_coordinates is not None:
            for loop, texture_coordinate in zip(face.loops, texture_coordinates):
                loop[self.uv_layer].uv = texture_coordinate
        return face

    def random_offset(self):
        return self.random_source.random() * 7.0

    def to_object(self, name, collection, recalculate_normals=True, allow_open_edges=False, origin=None):
        if origin is not None:
            for vertex in self.mesh.verts:
                vertex.co -= Vector(origin)
        if recalculate_normals:
            bmesh.ops.recalc_face_normals(self.mesh, faces=self.mesh.faces)
        many_sided_faces = [face for face in self.mesh.faces if len(face.verts) > 4]
        if many_sided_faces:
            bmesh.ops.triangulate(self.mesh, faces=many_sided_faces, quad_method="BEAUTY", ngon_method="BEAUTY")
        for face in self.mesh.faces:
            face.smooth = False
        open_edge_count = sum(1 for edge in self.mesh.edges if not edge.is_manifold)
        if open_edge_count and not allow_open_edges:
            print(f"WARNING {name}: {open_edge_count} edges are not shared by exactly two faces")
        mesh_data = bpy.data.meshes.new(name)
        self.mesh.to_mesh(mesh_data)
        self.mesh.free()
        for material_name in self.material_names:
            mesh_data.materials.append(get_material(material_name))
        scene_object = bpy.data.objects.new(name, mesh_data)
        scene_object["export_name"] = name
        if origin is not None:
            scene_object.location = Vector(origin)
        collection.objects.link(scene_object)
        return scene_object


def rotation_about_z(degrees):
    return Matrix.Rotation(math.radians(degrees), 3, "Z")


def rotation_from_euler_degrees(x_degrees, y_degrees, z_degrees):
    return (
        Matrix.Rotation(math.radians(z_degrees), 3, "Z")
        @ Matrix.Rotation(math.radians(y_degrees), 3, "Y")
        @ Matrix.Rotation(math.radians(x_degrees), 3, "X")
    )


def add_box(builder, centre, size, material_name, orientation=None, grain_axis=None, jitter=0.0,
            texture_tile=WOOD_TILE_METRES):
    orientation = orientation if orientation is not None else Matrix.Identity(3)
    half_size = Vector(size) / 2
    if grain_axis is None:
        grain_axis = max(range(3), key=lambda axis: half_size[axis])
    local_corners = {}
    vertices = {}
    for signs in itertools.product((-1, 1), repeat=3):
        local_corner = Vector([
            signs[axis] * half_size[axis] + builder.random_source.uniform(-jitter, jitter) for axis in range(3)
        ])
        local_corners[signs] = local_corner
        vertices[signs] = builder.add_vertex(Vector(centre) + orientation @ local_corner)
    across_offset = builder.random_offset()
    along_offset = builder.random_offset()
    faces = []
    for normal_axis in range(3):
        first_axis, second_axis = [axis for axis in range(3) if axis != normal_axis]
        if normal_axis == grain_axis:
            across_axis, along_axis = first_axis, second_axis
        else:
            along_axis = grain_axis
            across_axis = first_axis if second_axis == grain_axis else second_axis
        for normal_sign in (-1, 1):
            corner_keys = []
            for first_sign, second_sign in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                signs = [0, 0, 0]
                signs[normal_axis] = normal_sign
                signs[first_axis] = first_sign
                signs[second_axis] = second_sign
                corner_keys.append(tuple(signs))
            texture_coordinates = [
                (
                    local_corners[key][across_axis] / texture_tile + across_offset + normal_sign * 0.37,
                    local_corners[key][along_axis] / texture_tile + along_offset,
                )
                for key in corner_keys
            ]
            faces.append(builder.add_face([vertices[key] for key in corner_keys], material_name, texture_coordinates))
    return faces


def round_profile(radius, side_count, start_degrees=0.0):
    return [
        (
            math.cos(math.radians(start_degrees) + math.tau * side_index / side_count) * radius,
            math.sin(math.radians(start_degrees) + math.tau * side_index / side_count) * radius,
        )
        for side_index in range(side_count)
    ]


def rectangle_profile(width, height):
    return [(-width / 2, -height / 2), (width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2)]


def add_sweep(builder, path_points, profile, material_name, up_reference=None, scales=None, closed_path=False,
              texture_tile=WOOD_TILE_METRES, cap_material_name=None):
    up_reference = Vector(up_reference) if up_reference is not None else Vector((0.0, 0.0, 1.0))
    path_points = [Vector(point) for point in path_points]
    point_count = len(path_points)
    rings = []
    for point_index, point in enumerate(path_points):
        if closed_path:
            previous_point = path_points[(point_index - 1) % point_count]
            next_point = path_points[(point_index + 1) % point_count]
        else:
            previous_point = path_points[max(point_index - 1, 0)]
            next_point = path_points[min(point_index + 1, point_count - 1)]
        tangent = (next_point - previous_point).normalized()
        side = tangent.cross(up_reference)
        if side.length < 1e-4:
            side = tangent.cross(Vector((0.0, 1.0, 0.0)))
        side.normalize()
        up = side.cross(tangent).normalized()
        scale = scales[point_index] if scales is not None else 1.0
        side_scale, up_scale = scale if isinstance(scale, tuple) else (scale, scale)
        rings.append([
            builder.add_vertex(point + side * across * side_scale + up * upward * up_scale)
            for across, upward in profile
        ])

    profile_count = len(profile)
    perimeter_positions = [0.0]
    for profile_index in range(profile_count):
        current_corner = Vector(profile[profile_index])
        next_corner = Vector(profile[(profile_index + 1) % profile_count])
        perimeter_positions.append(perimeter_positions[-1] + (next_corner - current_corner).length)
    path_positions = [0.0]
    for point_index in range(1, point_count + (1 if closed_path else 0)):
        path_positions.append(
            path_positions[-1] + (path_points[point_index % point_count] - path_points[point_index - 1]).length
        )
    across_offset = builder.random_offset()
    along_offset = builder.random_offset()

    segment_count = point_count if closed_path else point_count - 1
    for segment_index in range(segment_count):
        current_ring = rings[segment_index]
        next_ring = rings[(segment_index + 1) % point_count]
        for profile_index in range(profile_count):
            next_profile_index = (profile_index + 1) % profile_count
            texture_coordinates = [
                (perimeter_positions[profile_index] / texture_tile + across_offset,
                 path_positions[segment_index] / texture_tile + along_offset),
                (perimeter_positions[profile_index + 1] / texture_tile + across_offset,
                 path_positions[segment_index] / texture_tile + along_offset),
                (perimeter_positions[profile_index + 1] / texture_tile + across_offset,
                 path_positions[segment_index + 1] / texture_tile + along_offset),
                (perimeter_positions[profile_index] / texture_tile + across_offset,
                 path_positions[segment_index + 1] / texture_tile + along_offset),
            ]
            builder.add_face(
                [
                    current_ring[profile_index],
                    current_ring[next_profile_index],
                    next_ring[next_profile_index],
                    next_ring[profile_index],
                ],
                material_name,
                texture_coordinates,
            )
    if not closed_path:
        cap_texture_coordinates = [
            (across / texture_tile + across_offset, upward / texture_tile + along_offset) for across, upward in profile
        ]
        cap_material = cap_material_name or material_name
        builder.add_face(rings[0], cap_material, cap_texture_coordinates)
        builder.add_face(rings[-1], cap_material, cap_texture_coordinates)
    return rings


def add_prism(builder, outline, thickness, material_name, origin, along_direction, up_direction,
              texture_tile=WOOD_TILE_METRES):
    along_direction = Vector(along_direction).normalized()
    up_direction = Vector(up_direction).normalized()
    normal_direction = along_direction.cross(up_direction).normalized()
    across_offset = builder.random_offset()
    along_offset = builder.random_offset()
    front_vertices = []
    back_vertices = []
    face_texture = []
    for along, upward in outline:
        position = Vector(origin) + along_direction * along + up_direction * upward
        front_vertices.append(builder.add_vertex(position + normal_direction * thickness / 2))
        back_vertices.append(builder.add_vertex(position - normal_direction * thickness / 2))
        face_texture.append((upward / texture_tile + across_offset, along / texture_tile + along_offset))
    builder.add_face(front_vertices, material_name, face_texture)
    builder.add_face(list(reversed(back_vertices)), material_name, list(reversed(face_texture)))
    corner_count = len(outline)
    for corner_index in range(corner_count):
        next_index = (corner_index + 1) % corner_count
        edge_texture = [
            (across_offset + 0.5, outline[corner_index][0] / texture_tile + along_offset),
            (across_offset + 0.5, outline[next_index][0] / texture_tile + along_offset),
            (across_offset + 0.5 + thickness / texture_tile, outline[next_index][0] / texture_tile + along_offset),
            (across_offset + 0.5 + thickness / texture_tile, outline[corner_index][0] / texture_tile + along_offset),
        ]
        builder.add_face(
            [front_vertices[corner_index], front_vertices[next_index], back_vertices[next_index],
             back_vertices[corner_index]],
            material_name, edge_texture,
        )
    return normal_direction


def build_jittered_sphere(random_source, subdivisions, tangent_jitter, radial_jitter, flat_cuts):
    sphere_mesh = bmesh.new()
    bmesh.ops.create_icosphere(sphere_mesh, subdivisions=subdivisions, radius=1.0)
    cut_planes = []
    for _ in range(flat_cuts):
        cut_direction = Vector((
            random_source.uniform(-1.0, 1.0),
            random_source.uniform(-1.0, 1.0),
            random_source.uniform(-0.25, 1.0),
        )).normalized()
        cut_planes.append((cut_direction, random_source.uniform(0.62, 0.88)))
    for vertex in sphere_mesh.verts:
        direction = vertex.co.normalized()
        tangent_offset = Vector((
            random_source.uniform(-1.0, 1.0),
            random_source.uniform(-1.0, 1.0),
            random_source.uniform(-1.0, 1.0),
        ))
        tangent_offset -= direction * tangent_offset.dot(direction)
        direction = (direction + tangent_offset * tangent_jitter).normalized()
        position = direction * (1.0 - random_source.random() * radial_jitter)
        for cut_direction, cut_distance in cut_planes:
            excess = position.dot(cut_direction) - cut_distance
            if excess > 0.0:
                position -= cut_direction * excess
        vertex.co = position
    return sphere_mesh


def add_blob(builder, centre, radii, material_name, seed, subdivisions=2, tangent_jitter=0.1, radial_jitter=0.08,
             flat_cuts=0, floor_height=None, orientation=None):
    random_source = random.Random(seed)
    sphere_mesh = build_jittered_sphere(random_source, subdivisions, tangent_jitter, radial_jitter, flat_cuts)
    orientation = orientation if orientation is not None else Matrix.Identity(3)
    new_vertices = {}
    for vertex in sphere_mesh.verts:
        position = Vector(centre) + orientation @ Vector((
            vertex.co.x * radii[0], vertex.co.y * radii[1], vertex.co.z * radii[2]
        ))
        if floor_height is not None:
            position.z = max(position.z, floor_height)
        new_vertices[vertex.index] = builder.add_vertex(position)
    new_faces = []
    for face in sphere_mesh.faces:
        new_faces.append(builder.add_face([new_vertices[vertex.index] for vertex in face.verts], material_name))
    unit_directions = {vertex.index: vertex.co.copy() for vertex in sphere_mesh.verts}
    sphere_mesh.free()
    return new_vertices, new_faces, unit_directions


def export_collection_as_fbx(scene, collection, file_path):
    export_names = {scene_object["export_name"] for scene_object in collection.objects}
    for scene_object in scene.objects:
        scene_object.select_set(False)
        if scene_object.name in export_names and scene_object.name not in collection.objects:
            scene_object.name = f"{scene_object.name}.other"
    for scene_object in collection.objects:
        scene_object.name = scene_object["export_name"]
        scene_object.select_set(True)
    bpy.ops.export_scene.fbx(
        filepath=str(file_path),
        use_selection=True,
        object_types={"MESH"},
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_UNITS",
        bake_space_transform=True,
        mesh_smooth_type="FACE",
        bake_anim=False,
        add_leaf_bones=False,
    )


def collection_bounds(collection):
    minimum_corner = Vector((math.inf, math.inf, math.inf))
    maximum_corner = Vector((-math.inf, -math.inf, -math.inf))
    for scene_object in collection.objects:
        if scene_object.type != "MESH":
            continue
        for vertex in scene_object.data.vertices:
            world_position = scene_object.matrix_world @ vertex.co
            for axis in range(3):
                minimum_corner[axis] = min(minimum_corner[axis], world_position[axis])
                maximum_corner[axis] = max(maximum_corner[axis], world_position[axis])
    return minimum_corner, maximum_corner


def print_statistics(collection):
    total_triangles = 0
    for scene_object in collection.objects:
        scene_object.data.calc_loop_triangles()
        triangle_count = len(scene_object.data.loop_triangles)
        total_triangles += triangle_count
        material_names = ", ".join(material.name for material in scene_object.data.materials)
        print(f"STATS {collection.name}/{scene_object.name}: {triangle_count} triangles, materials {material_names}")
    minimum_corner, maximum_corner = collection_bounds(collection)
    size = maximum_corner - minimum_corner
    print(f"STATS {collection.name} total: {total_triangles} triangles, "
          f"size x={size.x:.2f} y={size.y:.2f} z={size.z:.2f}, "
          f"lowest z={minimum_corner.z:.2f}, highest z={maximum_corner.z:.2f}")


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


def add_flat_plane(collection, name, hex_colour, minimum_x, maximum_x, minimum_y, maximum_y, height):
    plane_mesh = bmesh.new()
    corners = [
        plane_mesh.verts.new((minimum_x, minimum_y, height)),
        plane_mesh.verts.new((maximum_x, minimum_y, height)),
        plane_mesh.verts.new((maximum_x, maximum_y, height)),
        plane_mesh.verts.new((minimum_x, maximum_y, height)),
    ]
    plane_mesh.faces.new(corners)
    plane_data = bpy.data.meshes.new(name)
    plane_mesh.to_mesh(plane_data)
    plane_mesh.free()
    plane_data.materials.append(create_plain_material(name, hex_colour, 0.9))
    plane_object = bpy.data.objects.new(name, plane_data)
    collection.objects.link(plane_object)
    return plane_object


class PreviewStage:
    def __init__(self, scene, output_directory, stage_scale=1.0):
        self.scene = scene
        self.output_directory = output_directory
        self.collection = create_collection(scene, "PreviewStage")
        self.stage_scale = stage_scale

        backdrop_mesh = bmesh.new()
        profile = [(-14.0, 0.0), (3.0, 0.0)]
        sweep_radius = 3.0
        sweep_segment_count = 16
        for segment_index in range(1, sweep_segment_count + 1):
            angle = math.radians(-90.0 + 90.0 * segment_index / sweep_segment_count)
            profile.append((3.0 + math.cos(angle) * sweep_radius, sweep_radius + math.sin(angle) * sweep_radius))
        profile.append((3.0 + sweep_radius, 16.0))
        left_edge = [
            backdrop_mesh.verts.new((-22.0 * stage_scale, depth * stage_scale, height * stage_scale))
            for depth, height in profile
        ]
        right_edge = [
            backdrop_mesh.verts.new((22.0 * stage_scale, depth * stage_scale, height * stage_scale))
            for depth, height in profile
        ]
        for profile_index in range(len(profile) - 1):
            face = backdrop_mesh.faces.new((
                left_edge[profile_index],
                right_edge[profile_index],
                right_edge[profile_index + 1],
                left_edge[profile_index + 1],
            ))
            face.smooth = True
        backdrop_data = bpy.data.meshes.new("PreviewBackdrop")
        backdrop_mesh.to_mesh(backdrop_data)
        backdrop_mesh.free()
        self.backdrop_material = create_plain_material("PreviewBackdrop", SNOW_GROUND_HEX, 0.9)
        backdrop_data.materials.append(self.backdrop_material)
        self.collection.objects.link(bpy.data.objects.new("PreviewBackdrop", backdrop_data))

        self.water_plane = add_flat_plane(
            self.collection, "PreviewWater", WATER_GROUND_HEX,
            -22.0 * stage_scale, 22.0 * stage_scale, -14.0 * stage_scale, 0.0, 0.004,
        )
        self.water_plane.hide_render = True

        key_light_data = bpy.data.lights.new("PreviewKeyLight", "SUN")
        key_light_data.energy = 1.85
        key_light_data.angle = math.radians(14.0)
        key_light_data.color = (1.0, 0.97, 0.92)
        key_light = bpy.data.objects.new("PreviewKeyLight", key_light_data)
        self.collection.objects.link(key_light)
        aim_object(key_light, Vector((-3.2, -4.0, 6.0)), Vector((0.0, 0.0, 0.0)))

        fill_light_data = bpy.data.lights.new("PreviewFillLight", "SUN")
        fill_light_data.energy = 0.55
        fill_light_data.angle = math.radians(40.0)
        fill_light_data.color = (0.9, 0.94, 1.0)
        fill_light_data.use_shadow = False
        fill_light = bpy.data.objects.new("PreviewFillLight", fill_light_data)
        self.collection.objects.link(fill_light)
        aim_object(fill_light, Vector((5.0, -3.0, 2.5)), Vector((0.0, 0.0, 0.5)))

        world = bpy.data.worlds.new("PreviewWorld")
        if world.node_tree is None:
            world.use_nodes = True
        background_node = next(node for node in world.node_tree.nodes if node.type == "BACKGROUND")
        background_node.inputs["Color"].default_value = (0.86, 0.9, 1.0, 1.0)
        background_node.inputs["Strength"].default_value = 0.5
        scene.world = world

        camera_data = bpy.data.cameras.new("PreviewCamera")
        camera_data.lens = PREVIEW_LENS
        camera_data.sensor_width = PREVIEW_SENSOR_WIDTH
        camera_data.clip_end = 400.0
        self.camera = bpy.data.objects.new("PreviewCamera", camera_data)
        self.collection.objects.link(self.camera)
        scene.camera = self.camera

        scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
        for setting_name, setting_value in (("taa_render_samples", 64), ("use_shadows", True), ("use_raytracing", True)):
            if hasattr(scene.eevee, setting_name):
                setattr(scene.eevee, setting_name, setting_value)

    def set_ground(self, ground, shore_line=0.0):
        water_colour = linear_colour_from_hex(WATER_GROUND_HEX)
        snow_colour = linear_colour_from_hex(SNOW_GROUND_HEX)
        shader_node = next(node for node in self.backdrop_material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        shader_node.inputs["Base Color"].default_value = water_colour if ground == "water" else snow_colour
        self.water_plane.hide_render = ground != "shore"
        self.water_plane.location = (0.0, shore_line, 0.0)

    def render(self, file_name, target, azimuth_degrees, elevation_degrees, distance, width=1000, height=1000):
        self.scene.render.resolution_x = width
        self.scene.render.resolution_y = height
        aim_object(
            self.camera,
            Vector(target) + direction_from_angles(azimuth_degrees, elevation_degrees) * distance,
            Vector(target),
        )
        self.scene.render.filepath = str(self.output_directory / file_name)
        bpy.ops.render.render(write_still=True)

    def render_model(self, name, collection, all_collections, ground="snow", shore_line=0.0, front_azimuth=28.0,
                     front_elevation=16.0, margin=1.25):
        for other_collection in all_collections:
            for scene_object in other_collection.objects:
                scene_object.hide_render = other_collection != collection
        self.set_ground(ground, shore_line)
        minimum_corner, maximum_corner = collection_bounds(collection)
        minimum_corner.z = max(minimum_corner.z, 0.0)
        centre = (minimum_corner + maximum_corner) / 2
        radius = (maximum_corner - minimum_corner).length / 2
        half_field_of_view = math.atan(PREVIEW_SENSOR_WIDTH / 2 / PREVIEW_LENS)
        distance = radius / math.sin(half_field_of_view) * margin
        self.render(f"preview-{name}-front.png", centre, front_azimuth, front_elevation, distance)
        self.render(f"preview-{name}-game.png", centre, 12.0, 50.0, distance)
        for other_collection in all_collections:
            for scene_object in other_collection.objects:
                scene_object.hide_render = False

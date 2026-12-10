import math
import pathlib

import bmesh
import bpy
from mathutils import Matrix, Vector

LANDMARKS_DIRECTORY = pathlib.Path(__file__).resolve().parent
MODELS_DIRECTORY = LANDMARKS_DIRECTORY.parent.parent
TEXTURE_DIRECTORY = MODELS_DIRECTORY / "textures"

WOOD_TILE_METRES = 0.8
KNIT_TILE_METRES = 0.3
KNIT_NORMAL_STRENGTH = 1.0
GROUND_COLOUR = "#CFE3EC"
PLAYER_IMPORT_SCALE = 1.6
FULL_SNOWBALL_DIAMETER = 1.28

MATERIAL_SPECIFICATIONS = {
    "PropWood": ("#9A6B45", 0.8, "wood"),
    "PropWoodDark": ("#6B452C", 0.85, "wood"),
    "Snow": ("#F4F7FA", 0.6, "plain"),
    "SnowShade": ("#D6E6EF", 0.7, "plain"),
    "Stone": ("#8E959C", 0.85, "plain"),
    "StoneDark": ("#5E646B", 0.85, "plain"),
    "Ice": ("#BEE5F0", 0.25, "plain"),
    "IceDeep": ("#7FC4DC", 0.3, "plain"),
    "WaterDark": ("#1B4A6B", 0.25, "plain"),
    "KnitNeutral": ("#EDE3CF", 0.8, "knit"),
    "Charcoal": ("#2E2A28", 0.9, "plain"),
    "Metal": ("#A9B2BA", 0.6, "plain"),
    "Rope": ("#C9A66B", 0.9, "plain"),
    "Carrot": ("#F08A2C", 0.8, "plain"),
    "Flame": ("#FF8A1F", 0.6, "emissive"),
    "FlameCore": ("#FFD66B", 0.6, "emissive"),
}
EMISSION_STRENGTHS = {"Flame": 0.85, "FlameCore": 1.1}
TILE_METRES_BY_KIND = {"wood": WOOD_TILE_METRES, "knit": KNIT_TILE_METRES}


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
    return material


def principled_node(material):
    return next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")


def load_texture(file_name, is_colour):
    image = bpy.data.images.load(str(TEXTURE_DIRECTORY / file_name), check_existing=True)
    if not is_colour:
        image.colorspace_settings.name = "Non-Color"
    return image


def tint_with_texture(material, file_name, hex_colour):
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
    links.new(multiplied_output, principled_node(material).inputs["Base Color"])


def add_knit_normal(material):
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    normal_image_node = nodes.new("ShaderNodeTexImage")
    normal_image_node.image = load_texture("knit-normal.png", is_colour=False)
    normal_map_node = nodes.new("ShaderNodeNormalMap")
    normal_map_node.inputs["Strength"].default_value = KNIT_NORMAL_STRENGTH
    links.new(normal_image_node.outputs["Color"], normal_map_node.inputs["Color"])
    links.new(normal_map_node.outputs["Normal"], principled_node(material).inputs["Normal"])


def get_material(name):
    existing_material = bpy.data.materials.get(name)
    if existing_material is not None:
        return existing_material
    hex_colour, roughness, kind = MATERIAL_SPECIFICATIONS[name]
    material = create_plain_material(name, hex_colour, roughness)
    if kind == "wood":
        tint_with_texture(material, "wood-albedo.png", hex_colour)
    elif kind == "knit":
        tint_with_texture(material, "knit-albedo.png", hex_colour)
        add_knit_normal(material)
    elif kind == "emissive":
        shader_node = principled_node(material)
        shader_node.inputs["Emission Color"].default_value = linear_colour_from_hex(hex_colour)
        shader_node.inputs["Emission Strength"].default_value = EMISSION_STRENGTHS[name]
    return material


def polygon_normal(corners):
    normal = Vector((0.0, 0.0, 0.0))
    for corner_index, corner in enumerate(corners):
        next_corner = corners[(corner_index + 1) % len(corners)]
        normal.x += (corner.y - next_corner.y) * (corner.z + next_corner.z)
        normal.y += (corner.z - next_corner.z) * (corner.x + next_corner.x)
        normal.z += (corner.x - next_corner.x) * (corner.y + next_corner.y)
    if normal.length < 1e-12:
        return Vector((0.0, 0.0, 1.0))
    return normal.normalized()


def average_point(points):
    return sum(points, Vector((0.0, 0.0, 0.0))) / len(points)


def planar_coordinates(corners, face_normal, along_direction, tile_metres):
    along = along_direction - face_normal * along_direction.dot(face_normal)
    if along.length < 1e-4:
        along = face_normal.orthogonal()
    along.normalize()
    across = along.cross(face_normal).normalized()
    return [(corner.dot(across) / tile_metres, corner.dot(along) / tile_metres) for corner in corners]


def perpendicular_axes(direction):
    first_axis = direction.orthogonal().normalized()
    second_axis = direction.cross(first_axis).normalized()
    return first_axis, second_axis


def circle_points(centre, first_axis, second_axis, first_radius, second_radius, side_count, phase_degrees=0.0):
    points = []
    for side_index in range(side_count):
        angle = math.radians(phase_degrees) + 2 * math.pi * side_index / side_count
        points.append(centre + first_axis * math.cos(angle) * first_radius + second_axis * math.sin(angle) * second_radius)
    return points


def lathe_rings(centre, profile, side_count, random_source=None, radius_jitter=0.0, twist_degrees_per_ring=0.0,
                phase_degrees=0.0, squash=(1.0, 1.0), lean=(0.0, 0.0)):
    rings = []
    base = Vector(centre)
    for ring_index, (radius, height) in enumerate(profile):
        ring_centre = base + Vector((lean[0] * height, lean[1] * height, height))
        ring = []
        for side_index in range(side_count):
            angle = math.radians(phase_degrees + twist_degrees_per_ring * ring_index) + 2 * math.pi * side_index / side_count
            jittered_radius = radius
            if random_source is not None and radius_jitter > 0:
                jittered_radius = radius * (1 + random_source.uniform(-radius_jitter, radius_jitter))
            ring.append(ring_centre + Vector((
                math.cos(angle) * jittered_radius * squash[0],
                math.sin(angle) * jittered_radius * squash[1],
                0.0,
            )))
        rings.append(ring)
    return rings


class MeshBuilder:
    def __init__(self):
        self.mesh = bmesh.new()
        self.uv_layer = self.mesh.loops.layers.uv.verify()
        self.material_names = []

    def material_index(self, material_name):
        if material_name not in self.material_names:
            self.material_names.append(material_name)
        return self.material_names.index(material_name)

    def add_face(self, points, material_name, away_from=None, toward=None, texture_along=None):
        corners = [Vector(point) for point in points]
        normal = polygon_normal(corners)
        centre = average_point(corners)
        must_flip = False
        if away_from is not None:
            must_flip = normal.dot(centre - Vector(away_from)) < 0
        elif toward is not None:
            must_flip = normal.dot(Vector(toward) - centre) < 0
        if must_flip:
            corners.reverse()
            normal = -normal
        face = self.mesh.faces.new([self.mesh.verts.new(corner) for corner in corners])
        face.material_index = self.material_index(material_name)
        kind = MATERIAL_SPECIFICATIONS[material_name][2]
        if kind in TILE_METRES_BY_KIND:
            along_direction = Vector(texture_along) if texture_along is not None else Vector((0.0, 0.0, 1.0))
            coordinates = planar_coordinates(corners, normal, along_direction, TILE_METRES_BY_KIND[kind])
            for loop, coordinate in zip(face.loops, coordinates):
                loop[self.uv_layer].uv = coordinate
        return face

    def add_bevelled_panel(self, base_corners, outward, raise_height, bevel_width, panel_material_name,
                           bevel_material_name):
        corners = [Vector(corner) for corner in base_corners]
        outward_direction = Vector(outward).normalized()
        corner_count = len(corners)
        panel_corners = []
        for corner_index, corner in enumerate(corners):
            toward_next = (corners[(corner_index + 1) % corner_count] - corner).normalized()
            toward_previous = (corners[corner_index - 1] - corner).normalized()
            panel_corners.append(
                corner + (toward_next + toward_previous) * bevel_width + outward_direction * raise_height
            )
        inside_point = average_point(corners) - outward_direction
        self.add_face(panel_corners, panel_material_name, away_from=inside_point)
        for corner_index in range(corner_count):
            next_index = (corner_index + 1) % corner_count
            self.add_face(
                [corners[corner_index], corners[next_index], panel_corners[next_index], panel_corners[corner_index]],
                bevel_material_name,
                away_from=inside_point,
            )

    def add_hexahedron(self, bottom_corners, top_corners, side_material_name, top_material_name=None,
                       bottom_material_name=None, texture_along=None, include_bottom=True):
        bottom = [Vector(corner) for corner in bottom_corners]
        top = [Vector(corner) for corner in top_corners]
        inside_point = average_point(bottom + top)
        self.add_face(top, top_material_name or side_material_name, away_from=inside_point, texture_along=texture_along)
        if include_bottom:
            self.add_face(bottom, bottom_material_name or side_material_name, away_from=inside_point,
                          texture_along=texture_along)
        for corner_index in range(4):
            next_index = (corner_index + 1) % 4
            self.add_face(
                [bottom[corner_index], bottom[next_index], top[next_index], top[corner_index]],
                side_material_name,
                away_from=inside_point,
                texture_along=texture_along,
            )

    def add_rings(self, rings, side_material_names, start_cap_material_name=None, end_cap_material_name=None,
                  start_point=None, end_point=None, texture_around=False, closed=True):
        ring_centres = [average_point(ring) for ring in rings]
        side_count = len(rings[0])
        if isinstance(side_material_names, str):
            side_material_names = [side_material_names] * max(len(rings) - 1, 1)
        span_count = side_count if closed else side_count - 1
        overall_axis = ring_centres[-1] - ring_centres[0] if len(rings) > 1 else Vector((0.0, 0.0, 1.0))
        for band_index in range(len(rings) - 1):
            lower_ring = rings[band_index]
            upper_ring = rings[band_index + 1]
            inside_point = (ring_centres[band_index] + ring_centres[band_index + 1]) / 2
            axis_direction = ring_centres[band_index + 1] - ring_centres[band_index]
            if axis_direction.length < 1e-6:
                axis_direction = overall_axis
            for side_index in range(span_count):
                next_index = (side_index + 1) % side_count
                along = lower_ring[next_index] - lower_ring[side_index] if texture_around else axis_direction
                self.add_face(
                    [lower_ring[side_index], lower_ring[next_index], upper_ring[next_index], upper_ring[side_index]],
                    side_material_names[band_index],
                    away_from=inside_point,
                    texture_along=along,
                )
        cap_texture_direction = rings[0][1] - rings[0][0]
        if start_cap_material_name is not None:
            self.add_face(rings[0], start_cap_material_name, away_from=ring_centres[0] + overall_axis,
                          texture_along=cap_texture_direction)
        if end_cap_material_name is not None:
            self.add_face(rings[-1], end_cap_material_name, away_from=ring_centres[-1] - overall_axis,
                          texture_along=cap_texture_direction)
        for fan_point, fan_ring, fan_material_name, fan_inside in (
            (start_point, rings[0], side_material_names[0], ring_centres[0]),
            (end_point, rings[-1], side_material_names[-1], ring_centres[-1]),
        ):
            if fan_point is None:
                continue
            for side_index in range(span_count):
                next_index = (side_index + 1) % side_count
                self.add_face(
                    [fan_ring[side_index], fan_ring[next_index], Vector(fan_point)],
                    fan_material_name,
                    away_from=fan_inside,
                    texture_along=Vector(fan_point) - fan_inside,
                )

    def add_stick(self, start, end, start_radius, end_radius, side_count, side_material_name,
                  cap_material_name=None, phase_degrees=0.0):
        start_point = Vector(start)
        end_point = Vector(end)
        first_axis, second_axis = perpendicular_axes((end_point - start_point).normalized())
        rings = [
            circle_points(start_point, first_axis, second_axis, start_radius, start_radius, side_count, phase_degrees),
            circle_points(end_point, first_axis, second_axis, end_radius, end_radius, side_count, phase_degrees),
        ]
        cap_name = cap_material_name or side_material_name
        self.add_rings(rings, side_material_name, start_cap_material_name=cap_name, end_cap_material_name=cap_name)

    def add_blob(self, centre, radii, material_name, random_source, jitter=0.12, subdivisions=1,
                 rotation_degrees=0.0, floor_height=None):
        created = bmesh.ops.create_icosphere(self.mesh, subdivisions=subdivisions, radius=1.0)
        vertices = created["verts"]
        rotation = Matrix.Rotation(math.radians(rotation_degrees), 3, "Z")
        blob_centre = Vector(centre)
        for vertex in vertices:
            direction = vertex.co.normalized()
            stretch = 1 + random_source.uniform(-jitter, jitter)
            position = rotation @ Vector((
                direction.x * radii[0] * stretch,
                direction.y * radii[1] * stretch,
                direction.z * radii[2] * stretch,
            )) + blob_centre
            if floor_height is not None:
                position.z = max(position.z, floor_height)
            vertex.co = position
        slot_index = self.material_index(material_name)
        for face in {face for vertex in vertices for face in vertex.link_faces}:
            face.material_index = slot_index

    def add_rock(self, centre, radii, material_name, random_source, point_count=11, rotation_degrees=0.0,
                 floor_height=None):
        rock_centre = Vector(centre)
        rotation = Matrix.Rotation(math.radians(rotation_degrees), 3, "Z")
        vertices = []
        for point_index in range(point_count):
            height_fraction = -0.7 + 1.7 * (point_index + random_source.uniform(0.0, 1.0)) / point_count
            angle = 2.4 * point_index + random_source.uniform(-0.5, 0.5)
            ring_scale = math.sqrt(max(1 - height_fraction * height_fraction, 0.0))
            reach = random_source.uniform(0.82, 1.08)
            position = rock_centre + rotation @ Vector((
                math.cos(angle) * ring_scale * radii[0] * reach,
                math.sin(angle) * ring_scale * radii[1] * reach,
                height_fraction * radii[2] * reach,
            ))
            if floor_height is not None:
                position.z = max(position.z, floor_height)
            vertices.append(self.mesh.verts.new(position))
        hull = bmesh.ops.convex_hull(self.mesh, input=vertices)
        hull_faces = [element for element in hull["geom"] if isinstance(element, bmesh.types.BMFace)]
        hull_centre = average_point([vertex.co for vertex in vertices])
        slot_index = self.material_index(material_name)
        for face in hull_faces:
            face.material_index = slot_index
            face.normal_update()
            if face.normal.dot(face.calc_center_median() - hull_centre) < 0:
                face.normal_flip()
        unused_vertices = [vertex for vertex in vertices if vertex.is_valid and not vertex.link_faces]
        if unused_vertices:
            bmesh.ops.delete(self.mesh, geom=unused_vertices, context="VERTS")

    def add_mound(self, centre, radii, height, material_name, random_source, rotation_degrees=0.0, side_count=7):
        mound_centre = Vector(centre)
        rotation = Matrix.Rotation(math.radians(rotation_degrees), 3, "Z")
        foot_ring = []
        shoulder_ring = []
        for side_index in range(side_count):
            angle = 2 * math.pi * (side_index + random_source.uniform(-0.2, 0.2)) / side_count
            reach = 1 + random_source.uniform(-0.18, 0.18)
            direction = Vector((math.cos(angle) * radii[0], math.sin(angle) * radii[1], 0.0))
            foot_ring.append(mound_centre + rotation @ (direction * reach))
            shoulder_ring.append(
                mound_centre
                + rotation @ (direction * reach * random_source.uniform(0.5, 0.64))
                + Vector((0.0, 0.0, height * random_source.uniform(0.62, 0.82)))
            )
        summit = mound_centre + rotation @ Vector((
            random_source.uniform(-0.12, 0.12) * radii[0],
            random_source.uniform(-0.12, 0.12) * radii[1],
            height,
        ))
        self.add_rings([foot_ring, shoulder_ring], material_name, end_point=summit)

    def bounds(self):
        minimum_corner = Vector([min(vertex.co[axis] for vertex in self.mesh.verts) for axis in range(3)])
        maximum_corner = Vector([max(vertex.co[axis] for vertex in self.mesh.verts) for axis in range(3)])
        return minimum_corner, maximum_corner

    def base_centre(self):
        minimum_corner, maximum_corner = self.bounds()
        return Vector((
            (minimum_corner.x + maximum_corner.x) / 2,
            (minimum_corner.y + maximum_corner.y) / 2,
            minimum_corner.z,
        ))

    def translate(self, offset):
        for vertex in self.mesh.verts:
            vertex.co += Vector(offset)

    def create_object(self, name, collection, origin=None):
        for face in self.mesh.faces:
            face.smooth = False
        origin_point = Vector(origin) if origin is not None else Vector((0.0, 0.0, 0.0))
        for vertex in self.mesh.verts:
            vertex.co -= origin_point
        mesh_data = bpy.data.meshes.new(name)
        self.mesh.to_mesh(mesh_data)
        self.mesh.free()
        for material_name in self.material_names:
            mesh_data.materials.append(get_material(material_name))
        scene_object = bpy.data.objects.new(name, mesh_data)
        scene_object.location = origin_point
        collection.objects.link(scene_object)
        return scene_object


def new_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def create_collection(scene, name):
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)
    return collection


def collection_bounds(collection):
    minimum_corner = Vector((math.inf, math.inf, math.inf))
    maximum_corner = Vector((-math.inf, -math.inf, -math.inf))
    for scene_object in collection.objects:
        for vertex in scene_object.data.vertices:
            world_position = scene_object.matrix_world @ vertex.co
            for axis in range(3):
                minimum_corner[axis] = min(minimum_corner[axis], world_position[axis])
                maximum_corner[axis] = max(maximum_corner[axis], world_position[axis])
    return minimum_corner, maximum_corner


def centre_collection_horizontally(collection):
    bpy.context.view_layer.update()
    minimum_corner, maximum_corner = collection_bounds(collection)
    offset = Vector((-(minimum_corner.x + maximum_corner.x) / 2, -(minimum_corner.y + maximum_corner.y) / 2, 0.0))
    for scene_object in collection.objects:
        scene_object.location += offset
    bpy.context.view_layer.update()


def print_statistics(collection):
    total_triangles = 0
    material_names = set()
    for scene_object in collection.objects:
        scene_object.data.calc_loop_triangles()
        triangle_count = len(scene_object.data.loop_triangles)
        total_triangles += triangle_count
        object_materials = [material.name for material in scene_object.data.materials]
        material_names.update(object_materials)
        print(f"STATS {collection.name}/{scene_object.name}: {triangle_count} triangles, {', '.join(object_materials)}")
    minimum_corner, maximum_corner = collection_bounds(collection)
    size = maximum_corner - minimum_corner
    print(f"STATS {collection.name} total: {total_triangles} triangles, "
          f"size x={size.x:.3f} y={size.y:.3f} z={size.z:.3f}, "
          f"lowest z={minimum_corner.z:.3f}, highest z={maximum_corner.z:.3f}, "
          f"materials {', '.join(sorted(material_names))}")


def export_collection_as_fbx(scene, collection, file_path):
    for scene_object in scene.objects:
        scene_object.select_set(False)
    for scene_object in collection.objects:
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


def save_blend(file_path):
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(file_path))
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_mainfile()


def finish_model(scene, output_directory, blend_name, collections):
    bpy.context.view_layer.update()
    for collection in collections:
        print_statistics(collection)
        export_collection_as_fbx(scene, collection, output_directory / f"{collection.name}.fbx")
    save_blend(output_directory / f"{blend_name}.blend")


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
    ground_extent = 400.0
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
    key_light_data.energy = 2.3
    key_light_data.angle = math.radians(10.0)
    key_light_data.color = (1.0, 0.97, 0.92)
    key_light = bpy.data.objects.new("PreviewKeyLight", key_light_data)
    stage_collection.objects.link(key_light)
    aim_object(key_light, Vector((-4.2, -3.6, 5.0)), Vector((0.0, 0.0, 0.0)))

    fill_light_data = bpy.data.lights.new("PreviewFillLight", "SUN")
    fill_light_data.energy = 0.45
    fill_light_data.angle = math.radians(40.0)
    fill_light_data.color = (0.88, 0.93, 1.0)
    fill_light_data.use_shadow = False
    fill_light = bpy.data.objects.new("PreviewFillLight", fill_light_data)
    stage_collection.objects.link(fill_light)
    aim_object(fill_light, Vector((5.0, -3.0, 2.5)), Vector((0.0, 0.0, 0.5)))

    world = bpy.data.worlds.new("PreviewWorld")
    if world.node_tree is None:
        world.use_nodes = True
    background_node = next(node for node in world.node_tree.nodes if node.type == "BACKGROUND")
    background_node.inputs["Color"].default_value = linear_colour_from_hex(GROUND_COLOUR)
    background_node.inputs["Strength"].default_value = 0.55
    scene.world = world

    camera_data = bpy.data.cameras.new("PreviewCamera")
    camera_data.lens = 85.0
    camera_data.clip_end = 1500.0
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
    aim_object(camera, Vector(target) + direction_from_angles(azimuth_degrees, elevation_degrees) * distance,
               Vector(target))
    scene.render.filepath = str(file_path)
    bpy.ops.render.render(write_still=True)


def render_model_previews(scene, output_directory, preview_name, target, distance, front_azimuth_degrees=24.0):
    camera = build_preview_stage(scene)
    render_shot(scene, camera, output_directory / f"preview-{preview_name}-front.png", target,
                front_azimuth_degrees, 17.0, distance)
    render_shot(scene, camera, output_directory / f"preview-{preview_name}-game.png", target,
                front_azimuth_degrees * 0.6, 50.0, distance)


def append_collection(blend_path, collection_name):
    with bpy.data.libraries.load(str(blend_path), link=False) as (source, target):
        target.collections = [collection_name]
    return target.collections[0]


def place_collection_copy(scene, source_collection, offset, uniform_scale=1.0, rotation_degrees=0.0):
    placement = (
        Matrix.Translation(Vector(offset))
        @ Matrix.Rotation(math.radians(rotation_degrees), 4, "Z")
        @ Matrix.Scale(uniform_scale, 4)
    )
    copies = []
    for source_object in source_collection.objects:
        if source_object.type != "MESH":
            continue
        placed_copy = source_object.copy()
        placed_copy.hide_render = False
        placed_copy.matrix_world = placement @ source_object.matrix_basis
        scene.collection.objects.link(placed_copy)
        copies.append(placed_copy)
    return copies

"""Low-poly sun-shaped game figure for Soslovica.

Run with Blender:
    blender -b --factory-startup --python models/generate_sun_figure.py

Outputs (next to this script):
    sun_figure.blend
    sun_figure.stl
    sun_figure_preview.png  (three-quarter view)
    sun_figure_top.png      (top view)

The figure is a short 12-lobed sun puck: 30 mm across the rounded ray tips,
6.6 mm high (about three coin thicknesses), with a shallow raised central
disc. Model units are millimetres (1 Blender unit = 1 mm).
"""

import math
import os

import bpy
from mathutils import Vector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BLEND_PATH = os.path.join(BASE_DIR, "sun_figure.blend")
STL_PATH = os.path.join(BASE_DIR, "sun_figure.stl")
PREVIEW_PATH = os.path.join(BASE_DIR, "sun_figure_preview.png")
TOP_PATH = os.path.join(BASE_DIR, "sun_figure_top.png")

# --- Dimensions (mm) -------------------------------------------------------
RAYS = 12
R_OUTER = 15.0          # rounded ray tips -> 30 mm overall diameter
R_INNER = 10.8          # valleys -> 21.6 mm across
PROFILE_SAMPLES_PER_RAY = 6
BODY_HEIGHT = 6.6       # ~3x a 2.2 mm coin
HUB_RADIUS = 7.2
HUB_HEIGHT = 0.55
BEVEL_WIDTH = 0.28


def make_material(name, color, roughness, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1.0)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is None:
        return mat
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def build_sun_mesh():
    """Build a low-poly 12-ray sun puck with a raised centre.

    The outline follows a smooth cosine wave: 12 rounded lobes with no sharp
    ray tips. Six samples per lobe keep the silhouette rounded while still
    faceted and low-poly.
    """
    import bmesh

    mesh = bpy.data.meshes.new("SunFigureMesh")
    bm = bmesh.new()

    count = RAYS * PROFILE_SAMPLES_PER_RAY
    outer_bottom = []
    outer_top = []
    hub_bottom = []
    hub_top = []

    for i in range(count):
        angle = math.tau * i / count
        wave = 0.5 + 0.5 * math.cos(RAYS * angle)
        radius = R_INNER + (R_OUTER - R_INNER) * wave
        x = radius * math.cos(angle)
        y = radius * math.sin(angle)
        outer_bottom.append(bm.verts.new((x, y, 0.0)))
        outer_top.append(bm.verts.new((x, y, BODY_HEIGHT)))

        hx = HUB_RADIUS * math.cos(angle)
        hy = HUB_RADIUS * math.sin(angle)
        hub_bottom.append(bm.verts.new((hx, hy, BODY_HEIGHT)))
        hub_top.append(bm.verts.new((hx, hy, BODY_HEIGHT + HUB_HEIGHT)))

    # Bottom face (winding is fixed by recalc_face_normals below).
    bm.faces.new(tuple(reversed(outer_bottom)))

    for i in range(count):
        j = (i + 1) % count
        # Outer wall.
        bm.faces.new((outer_bottom[i], outer_bottom[j], outer_top[j], outer_top[i]))
        # Flat ring around the raised centre.
        bm.faces.new((outer_top[i], outer_top[j], hub_bottom[j], hub_bottom[i]))
        # Vertical step of the centre hub.
        bm.faces.new((hub_bottom[i], hub_bottom[j], hub_top[j], hub_top[i]))

    # Raised central cap.
    bm.faces.new(tuple(hub_top))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return mesh


def look_at(obj, target):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001
    scene.unit_settings.length_unit = "MILLIMETERS"

    model_collection = bpy.data.collections.new("SunFigure")
    studio_collection = bpy.data.collections.new("Studio")
    scene.collection.children.link(model_collection)
    scene.collection.children.link(studio_collection)

    # --- Figure ------------------------------------------------------------
    mesh = build_sun_mesh()
    figure = bpy.data.objects.new("SunFigure", mesh)
    model_collection.objects.link(figure)
    figure["description"] = "Low-poly 12-ray sun game figure with rounded rays"
    figure["diameter_mm"] = R_OUTER * 2
    figure["body_height_mm"] = BODY_HEIGHT
    figure["total_height_mm"] = BODY_HEIGHT + HUB_HEIGHT
    figure["rays"] = RAYS

    gold = make_material("SunGold", (0.96, 0.58, 0.07), roughness=0.38, metallic=0.20)
    hub_mat = make_material("SunCenter", (0.72, 0.27, 0.025), roughness=0.48, metallic=0.12)
    figure.data.materials.append(gold)
    figure.data.materials.append(hub_mat)

    # Give the raised centre a darker amber tone so the sun disc reads clearly
    # from above. Do this before applying the bevel so the cap face keeps its
    # material assignment.
    for poly in figure.data.polygons:
        if poly.normal.z > 0.9 and poly.center.z > BODY_HEIGHT + 0.01:
            poly.material_index = 1

    bpy.context.view_layer.objects.active = figure
    figure.select_set(True)
    bevel = figure.modifiers.new("Low-poly chamfer", "BEVEL")
    bevel.width = BEVEL_WIDTH
    bevel.segments = 1
    bevel.limit_method = "ANGLE"
    bevel.angle_limit = math.radians(25.0)
    bpy.ops.object.modifier_apply(modifier=bevel.name)

    # Keep the low-poly look: faceted flat shading.
    for poly in figure.data.polygons:
        poly.use_smooth = False

    # --- Studio floor ------------------------------------------------------
    floor_mat = make_material("ParchmentFloor", (0.76, 0.68, 0.55), roughness=0.82)
    bpy.ops.mesh.primitive_plane_add(size=260.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "StudioFloor"
    floor.data.materials.append(floor_mat)
    for coll in list(floor.users_collection):
        coll.objects.unlink(floor)
    studio_collection.objects.link(floor)

    # --- Lights ------------------------------------------------------------
    def add_sun_light(name, direction, energy, angle_deg):
        light = bpy.data.lights.new(name, "SUN")
        light.energy = energy
        light.angle = math.radians(angle_deg)
        obj = bpy.data.objects.new(name, light)
        studio_collection.objects.link(obj)
        obj.location = (0.0, 0.0, 80.0)
        obj.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
        return obj

    add_sun_light("KeyLight", (-0.8, -0.7, 1.0), 4.2, 7.0)
    add_sun_light("FillLight", (0.9, -0.2, 0.5), 1.5, 18.0)
    add_sun_light("RimLight", (0.1, 1.0, 0.8), 2.2, 12.0)

    # --- Cameras -----------------------------------------------------------
    cam_3q_data = bpy.data.cameras.new("Camera_3Q")
    cam_3q_data.lens = 70.0
    cam_3q = bpy.data.objects.new("Camera_3Q", cam_3q_data)
    studio_collection.objects.link(cam_3q)
    cam_3q.location = (52.0, -58.0, 39.0)
    look_at(cam_3q, (0.0, 0.0, 3.2))

    cam_top_data = bpy.data.cameras.new("Camera_Top")
    cam_top_data.type = "ORTHO"
    cam_top_data.ortho_scale = 38.0
    cam_top = bpy.data.objects.new("Camera_Top", cam_top_data)
    studio_collection.objects.link(cam_top)
    cam_top.location = (0.0, 0.0, 80.0)
    cam_top.rotation_euler = (0.0, 0.0, 0.0)

    scene.camera = cam_3q

    # --- Render settings ---------------------------------------------------
    scene.render.engine = "BLENDER_EEVEE"
    try:
        scene.eevee.taa_render_samples = 64
    except AttributeError:
        pass
    scene.render.resolution_x = 900
    scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("ParchmentWorld")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.84, 0.78, 0.67, 1.0
    )
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.75
    scene.world = world

    # Save the source scene before rendering, so the .blend is usable even if
    # the preview render is interrupted.
    scene.camera = cam_3q
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)

    # --- Export printable STL ---------------------------------------------
    bpy.ops.object.select_all(action="DESELECT")
    figure.select_set(True)
    bpy.context.view_layer.objects.active = figure
    try:
        bpy.ops.wm.stl_export(
            filepath=STL_PATH,
            export_selected_objects=True,
            global_scale=1.0,
        )
    except (AttributeError, RuntimeError) as exc:
        print(f"STL export skipped: {exc}")

    # --- Previews ----------------------------------------------------------
    scene.camera = cam_3q
    scene.render.filepath = PREVIEW_PATH
    bpy.ops.render.render(write_still=True)

    scene.camera = cam_top
    scene.render.filepath = TOP_PATH
    bpy.ops.render.render(write_still=True)

    scene.camera = cam_3q
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"Saved {BLEND_PATH}")
    print(f"Saved {STL_PATH}")
    print(f"Saved {PREVIEW_PATH}")
    print(f"Saved {TOP_PATH}")


if __name__ == "__main__":
    main()

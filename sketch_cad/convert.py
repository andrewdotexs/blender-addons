"""Conversione sketch → geometria Blender.

La mesh dell'oggetto sketch contiene solo i profili chiusi (un ngon per
loop, normale +Z); le linee restano nell'overlay. L'estrusione è un
modificatore Geometry Nodes con input Depth: cambiando la profondità il
solido si aggiorna senza ricostruire nulla.
"""

import bmesh
import bpy

from . import props
from .core import geom, profile, solver

MODIFIER_NAME = "SketchCAD Extrude"      # legacy: estrusione sullo sketch (pre-0.14)
NODE_GROUP_NAME = "SketchCAD Extrude"    # legacy
LINKED_GROUP_NAME = "SketchCAD Linked"   # legacy: mesh collegata senza estrusione
SOLID_GROUP_PREFIX = "SketchCAD Solid"   # riconoscimento (anche vecchi gruppi)
SOLID_GROUP_NAME = "SketchCAD Solid v2"  # mesh estrusa: estrusione per-faccia
REVOLVE_GROUP_NAME = "SketchCAD Revolve"  # profilo (solo bordo) per lo Screw
HEIGHT_ATTR = "scad_height"              # attributo faccia: altezza di estrusione


def profile_boundaries(obj, model):
    """Profili correnti dello sketch come [(signature, coords)].

    Loop (linee+archi+curve tessellati) e cerchi (dischi); la geometria di
    costruzione è esclusa. La firma identifica il profilo per l'altezza.
    """
    items = []
    for loop in profile.find_closed_loops(model):
        coords = profile.tessellate_loop(model, loop)
        if len(coords) >= 3:
            items.append((profile.loop_signature(loop), coords))
    for circle in model.circles.values():
        if circle.radius < 1e-9 or circle.construction:
            continue
        center = model.points[circle.center]
        items.append((f"C{circle.id}",
                      geom.circle_points((center.u, center.v), circle.radius)))
    return items


def sync_profiles(obj, items) -> None:
    """Allinea la collection `profiles` ai profili correnti (per firma).

    I nuovi profili ereditano default_height; le entry obsolete vengono
    rimosse. Conserva altezza ed esclusione dei profili che restano.
    """
    data = obj.sketch_cad
    current = [sig for sig, _ in items]
    with props.suspended_updates():
        for i in reversed(range(len(data.profiles))):
            if data.profiles[i].signature not in current:
                data.profiles.remove(i)
        existing = {p.signature for p in data.profiles}
        for sig in current:
            if sig not in existing:
                item = data.profiles.add()
                item.signature = sig
                item.height = data.default_height
                item.excluded = False


def rebuild_profile_mesh(obj) -> int:
    """Rigenera la mesh-profilo dai profili chiusi; ritorna quanti estrusi.

    Ogni faccia porta l'attributo HEIGHT_ATTR (altezza per-profilo) che il
    node group usa per estrudere; i profili esclusi non generano faccia.
    """
    model = props.load_model(obj)
    items = profile_boundaries(obj, model)
    sync_profiles(obj, items)
    heights = {p.signature: (p.height, p.excluded)
               for p in obj.sketch_cad.profiles}
    default = obj.sketch_cad.default_height

    bm = bmesh.new()
    layer = bm.faces.layers.float.new(HEIGHT_ATTR)
    faces = 0
    for sig, coords in items:
        height, excluded = heights.get(sig, (default, False))
        if excluded or len(coords) < 3:
            continue
        verts = [bm.verts.new((u, v, 0.0)) for u, v in coords]
        try:
            face = bm.faces.new(verts)
        except ValueError:
            continue  # faccia degenere o duplicata: profilo ignorato
        face[layer] = height
        faces += 1
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return faces


def resolve_and_update(obj, dragged=None) -> solver.SolveResult:
    """Risolve i vincoli e, se ok, persiste e rigenera la mesh-profilo.

    Le quote legate a un parametro di scena ricevono il suo valore prima
    del solve. In caso di fallimento i props restano intatti: la geometria
    rimane all'ultima soluzione valida.
    """
    model = props.load_model(obj)
    scene = bpy.context.scene
    if scene is not None:
        model.apply_parameters(props.scene_parameters(scene))
    result = solver.solve(model, dragged)
    if result.ok:
        props.save_model(model, obj)
        rebuild_profile_mesh(obj)
    return result


def socket_identifier(group, name, in_out='INPUT') -> str | None:
    """Identifier della IDProperty del modifier per un socket del gruppo."""
    for item in group.interface.items_tree:
        if (item.item_type == 'SOCKET' and item.in_out == in_out
                and item.name == name):
            return item.identifier
    return None


def depth_prop_identifier(group) -> str | None:
    """Identifier della IDProperty del modifier che pilota Depth."""
    return socket_identifier(group, "Depth")


def get_or_create_solid_group():
    """Node group della mesh estrusa: lo sketch (profilo 2D) entra via
    Object Info e viene estruso qui, con base chiusa.

    La sincronizzazione è del depsgraph: la mesh mostra lo sketch valutato
    senza alcun codice di sync; lo sketch resta un puro disegno 2D.
    """
    group = bpy.data.node_groups.get(SOLID_GROUP_NAME)
    if group is not None:
        return group

    group = bpy.data.node_groups.new(SOLID_GROUP_NAME, 'GeometryNodeTree')
    group.interface.new_socket(
        "Sketch", in_out='INPUT', socket_type='NodeSocketObject')
    group.interface.new_socket(
        "Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')

    group_in = group.nodes.new('NodeGroupInput')
    group_in.location = (-650, 0)
    group_out = group.nodes.new('NodeGroupOutput')
    group_out.location = (450, 0)
    info = group.nodes.new('GeometryNodeObjectInfo')
    info.location = (-450, 0)
    info.transform_space = 'RELATIVE'  # a trasformazione identità la mesh
    #                                    appare esattamente dove sta lo sketch
    # altezza per-faccia: ogni profilo estrude con la propria altezza
    height = group.nodes.new('GeometryNodeInputNamedAttribute')
    height.location = (-450, -200)
    height.data_type = 'FLOAT'
    height.inputs["Name"].default_value = HEIGHT_ATTR
    extrude = group.nodes.new('GeometryNodeExtrudeMesh')
    extrude.location = (-150, 100)
    extrude.mode = 'FACES'
    flip = group.nodes.new('GeometryNodeFlipFaces')
    flip.location = (-150, -150)
    join = group.nodes.new('GeometryNodeJoinGeometry')
    join.location = (120, 0)
    merge = group.nodes.new('GeometryNodeMergeByDistance')
    merge.location = (290, 0)
    merge.inputs["Distance"].default_value = 1e-5

    group.links.new(group_in.outputs["Sketch"], info.inputs["Object"])
    group.links.new(info.outputs["Geometry"], extrude.inputs["Mesh"])
    group.links.new(height.outputs["Attribute"], extrude.inputs["Offset Scale"])
    group.links.new(info.outputs["Geometry"], flip.inputs["Mesh"])
    group.links.new(extrude.outputs["Mesh"], join.inputs["Geometry"])
    group.links.new(flip.outputs["Mesh"], join.inputs["Geometry"])
    group.links.new(join.outputs["Geometry"], merge.inputs["Geometry"])
    group.links.new(merge.outputs["Geometry"], group_out.inputs["Geometry"])
    return group


def get_or_create_revolve_group():
    """Node group del profilo per la rivoluzione: lo sketch via Object Info,
    privato delle facce (resta il bordo) che lo Screw poi revolve."""
    group = bpy.data.node_groups.get(REVOLVE_GROUP_NAME)
    if group is not None:
        return group

    group = bpy.data.node_groups.new(REVOLVE_GROUP_NAME, 'GeometryNodeTree')
    group.interface.new_socket(
        "Sketch", in_out='INPUT', socket_type='NodeSocketObject')
    group.interface.new_socket(
        "Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')

    group_in = group.nodes.new('NodeGroupInput')
    group_in.location = (-400, 0)
    group_out = group.nodes.new('NodeGroupOutput')
    group_out.location = (200, 0)
    info = group.nodes.new('GeometryNodeObjectInfo')
    info.location = (-200, 0)
    info.transform_space = 'RELATIVE'
    delete = group.nodes.new('GeometryNodeDeleteGeometry')
    delete.location = (0, 0)
    delete.domain = 'FACE'
    delete.mode = 'ONLY_FACE'  # toglie le facce, tiene bordi e vertici

    group.links.new(group_in.outputs["Sketch"], info.inputs["Object"])
    group.links.new(info.outputs["Geometry"], delete.inputs["Geometry"])
    group.links.new(delete.outputs["Geometry"], group_out.inputs["Geometry"])
    return group


def sketches_collection(context):
    """La collection "Sketches" (creata se manca): casa di tutti gli sketch."""
    coll = bpy.data.collections.get("Sketches")
    if coll is None:
        coll = bpy.data.collections.new("Sketches")
        context.scene.collection.children.link(coll)
    return coll


def is_sketches_collection(coll) -> bool:
    return coll.name == "Sketches" or coll.name.startswith("Sketches.")


def normal_collection(context):
    """Collection di destinazione per gli oggetti che NON sono sketch.

    Se la collection attiva è "Sketches", ripiega sulla prima collection
    normale della scena (es. "Collection"), o sulla scene collection.
    """
    coll = context.collection
    if coll is not None and not is_sketches_collection(coll):
        return coll
    for child in context.scene.collection.children:
        if not is_sketches_collection(child):
            return child
    return context.scene.collection


def solid_modifier(obj):
    """Il modificatore "mesh estrusa" di obj, o None."""
    if obj is None or obj.type != 'MESH':
        return None
    for mod in obj.modifiers:
        if (mod.type == 'NODES' and mod.node_group is not None
                and (mod.node_group.name.startswith(SOLID_GROUP_PREFIX)
                     or mod.node_group.name.startswith(LINKED_GROUP_NAME)
                     or mod.node_group.name.startswith(REVOLVE_GROUP_NAME))):
            return mod
    return None


def linked_source(obj):
    """Lo sketch sorgente se obj è una mesh estrusa/collegata, altrimenti None."""
    mod = solid_modifier(obj)
    if mod is None:
        return None
    identifier = socket_identifier(mod.node_group, "Sketch")
    if identifier is None:
        return None
    return mod.get(identifier)


def linked_meshes_of(context, sketch):
    """Le mesh estruse/collegate che hanno sketch come sorgente."""
    return [o for o in context.scene.objects if linked_source(o) == sketch]

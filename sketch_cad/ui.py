"""Pannelli e menu di Sketch CAD."""

import bpy

from . import convert, props
from .core import constraints as C
from .core import expr, solver


class SKETCHCAD_PT_main(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Sketch"
    bl_label = "Sketch CAD"

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        row.operator("sketch_cad.new_sketch", icon='ADD')
        row.operator("sketch_cad.new_sketch_on_face", text="Su faccia",
                     icon='SNAP_FACE')

        obj = context.active_object
        if obj is not None and obj.sketch_cad.is_sketch and obj.mode == 'EDIT':
            warn = layout.box()
            warn.label(text="Sketch in Edit Mode", icon='ERROR')
            warn.label(text="Le modifiche manuali alla mesh")
            warn.label(text="verranno sovrascritte dai tool sketch.")
            warn.label(text="Per editare liberamente: Consolida.")
            return

        if obj is None or not obj.sketch_cad.is_sketch:
            source = convert.linked_source(obj) if obj is not None else None
            if source is not None:
                box = layout.box()
                box.label(text=f"Mesh estrusa da: {source.name}", icon='LINKED')
                box.label(text="Le altezze si modificano sullo sketch",
                          icon='INFO')
                box.operator("sketch_cad.edit_linked_sketch", icon='GREASEPENCIL')
                box.operator("sketch_cad.consolidate", icon='CHECKMARK')
            else:
                layout.label(text="Nessuno sketch attivo", icon='INFO')
            _draw_params(layout, context)
            return

        data = obj.sketch_cad
        box = layout.box()
        box.label(text=obj.name, icon='GREASEPENCIL')
        stats = [f"{len(data.points)} punti", f"{len(data.lines)} linee"]
        if len(data.circles):
            stats.append(f"{len(data.circles)} cerchi")
        if len(data.arcs):
            stats.append(f"{len(data.arcs)} archi")
        if len(data.cubics):
            stats.append(f"{len(data.cubics)} curve")
        box.label(text=" · ".join(stats))
        box.operator("sketch_cad.draw_line", icon='IPO_LINEAR')
        row = box.row(align=True)
        row.operator("sketch_cad.draw_circle", text="Cerchio", icon='MESH_CIRCLE')
        row.operator("sketch_cad.draw_arc", text="Arco", icon='CURVE_NCIRCLE')
        row.operator("sketch_cad.draw_cubic", text="Curva", icon='IPO_BEZIER')
        box.operator("sketch_cad.move_point", icon='EMPTY_ARROWS')
        row = box.row(align=True)
        row.operator("sketch_cad.trim", text="Taglia", icon='UNLINKED')
        row.operator("sketch_cad.split", text="Dividi", icon='MOD_PHYSICS')
        row = box.row(align=True)
        row.operator("sketch_cad.fillet", text="Raccordo", icon='SPHERECURVE')
        row.operator("sketch_cad.chamfer", text="Smusso", icon='MOD_BEVEL')
        row = box.row(align=True)
        row.operator("sketch_cad.mirror", text="Specchia", icon='MOD_MIRROR')
        row.operator("sketch_cad.offset", text="Offset", icon='MOD_OFFSET')
        row = box.row(align=True)
        row.operator("sketch_cad.linear_pattern", text="Serie lin.", icon='MOD_ARRAY')
        row.operator("sketch_cad.circular_pattern", text="Serie circ.", icon='MOD_ARRAY')
        box.operator("sketch_cad.project_geometry", icon='MOD_SHRINKWRAP')

        n_selected = (sum(1 for p in data.points if p.selected)
                      + sum(1 for l in data.lines if l.selected)
                      + sum(1 for c in data.circles if c.selected)
                      + sum(1 for a in data.arcs if a.selected)
                      + sum(1 for q in data.cubics if q.selected))
        row = box.row(align=True)
        row.operator("sketch_cad.select", icon='RESTRICT_SELECT_OFF')
        sub = row.row(align=True)
        sub.enabled = n_selected > 0
        sub.operator("sketch_cad.toggle_construction", text="", icon='IPO_CONSTANT')
        sub.operator("sketch_cad.delete_selected", text="", icon='TRASH')
        if n_selected:
            box.label(text=f"{n_selected} entità selezionate")

        cons = layout.box()
        cons.label(text="Vincoli", icon='CONSTRAINT')
        if not solver.available():
            cons.label(text="Solver non disponibile", icon='ERROR')
        else:
            row = cons.row(align=True)
            row.operator("sketch_cad.constrain_horizontal", text="H")
            row.operator("sketch_cad.constrain_vertical", text="V")
            row.operator("sketch_cad.constrain_distance", text="Distanza")
            row = cons.row(align=True)
            row.operator("sketch_cad.constrain_parallel", text="Parallele")
            row.operator("sketch_cad.constrain_perpendicular", text="Perpend.")
            row = cons.row(align=True)
            row.operator("sketch_cad.constrain_equal", text="Uguali")
            row.operator("sketch_cad.constrain_angle", text="Angolo")
            row = cons.row(align=True)
            row.operator("sketch_cad.constrain_radius", text="Raggio")
            row.operator("sketch_cad.constrain_tangent", text="Tangente")
            row = cons.row(align=True)
            row.operator("sketch_cad.constrain_symmetric", text="Simmetrici")
            row = cons.row(align=True)
            row.operator("sketch_cad.edit_dimension", icon='DRIVER_DISTANCE')
            row.operator("sketch_cad.move_dimension", text="", icon='ARROW_LEFTRIGHT')
        for c in data.constraints:
            row = cons.row(align=True)
            row.label(text=C.LABELS.get(c.type, c.type))
            if c.param:
                row.label(text=f"{c.param} = {c.value:.4g}", icon='DRIVER')
            elif c.type in (C.DISTANCE, C.RADIUS):
                row.prop(c, "value", text="")
            elif c.type == C.ANGLE:
                row.prop(c, "value_angle", text="")
            op = row.operator("sketch_cad.remove_constraint", text="", icon='X')
            op.constraint_id = c.id

        solid = layout.box()
        profiles = data.profiles
        n = len(profiles)
        label = "1 profilo chiuso" if n == 1 else f"{n} profili chiusi"
        solid.label(text=label, icon='MESH_DATA')
        solid.prop(data, "default_height", text="Altezza predef.")
        # lista profili: altezza per-profilo + escludi dall'estrusione
        for i, p in enumerate(profiles):
            row = solid.row(align=True)
            row.label(text=f"#{i + 1}", icon='MESH_DATA')
            sub = row.row(align=True)
            sub.enabled = not p.excluded
            sub.prop(p, "height", text="")
            row.prop(p, "excluded", text="", icon='HIDE_ON' if p.excluded
                     else 'HIDE_OFF')
        row = solid.row(align=True)
        row.operator("sketch_cad.extrude", text="Estrudi", icon='MOD_SOLIDIFY')
        row.operator("sketch_cad.revolve", text="Rivoluzione", icon='MOD_SCREW')
        target = data.target_object
        if target is not None:
            # provenienza dello "Sketch su faccia": per le booleane si usa
            # il modificatore Boolean di Blender sulla mesh estrusa
            solid.label(text=f"Su: {target.name}", icon='OBJECT_DATA')

        linked_meshes = convert.linked_meshes_of(context, obj)
        if linked_meshes:
            solid.operator("sketch_cad.back_to_linked",
                           text=f"Torna a {linked_meshes[0].name}",
                           icon='LOOP_BACK')
        solid.operator("sketch_cad.export_dxf", icon='EXPORT')

        _draw_params(layout, context)


def _draw_params(layout, context):
    """Tabella dei parametri di scena (condivisi da tutti gli sketch)."""
    box = layout.box()
    row = box.row(align=True)
    row.label(text="Parametri", icon='DRIVER')
    row.operator("sketch_cad.add_param", text="", icon='ADD')
    params = context.scene.sketch_cad_params
    errors = {}
    if len(params):
        _values, errors = expr.resolve_parameters(props.raw_parameters(context.scene))
    for p in params:
        row = box.row(align=True)
        row.label(text=p.name, icon='ERROR' if p.name in errors else 'NONE')
        if p.expression:
            row.label(text=f"= {p.expression}  ({p.value:.4g})")
        else:
            row.prop(p, "value", text="")
        op = row.operator("sketch_cad.edit_param", text="", icon='GREASEPENCIL')
        op.old_name = p.name
        op = row.operator("sketch_cad.remove_param", text="", icon='X')
        op.param_name = p.name


_classes = (
    SKETCHCAD_PT_main,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)

"""Editing dello sketch: selezione, cancellazione, trascinamento, trim."""

import math

import bpy

from .. import convert, pick, props
from ..core import constraints as C
from ..core import fillet as fillet_core
from ..core import mirror as mirror_core
from ..core import offset as offset_core
from ..core import pattern as pattern_core
from ..core import snap as snap_core
from ..core import solver, split, trim


def _delete_selection(obj) -> tuple[int, int, int] | None:
    """Cancella le entità selezionate; None se la selezione è vuota."""
    model = props.load_model(obj)
    if not model.selection:
        return None
    counts = model.delete_entities(model.selection)
    props.save_model(model, obj)
    convert.rebuild_profile_mesh(obj)
    return counts


class SKETCHCAD_OT_select(bpy.types.Operator):
    bl_idname = "sketch_cad.select"
    bl_label = "Seleziona"
    bl_description = (
        "Seleziona punti e linee: click (Shift estende, A tutto, click a "
        "vuoto azzera), X/Canc cancella la selezione, Esc esce"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Da lanciare nella viewport 3D")
            return {'CANCELLED'}
        self.obj = context.active_object
        context.window_manager.modal_handler_add(self)
        context.workspace.status_text_set(
            "Click: seleziona | Shift+click: estendi | A: tutto | "
            "X/Canc: cancella | Esc: esci")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}

        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                self._click(context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'A':
                model = props.load_model(self.obj)
                model.selection = (set(model.points) | set(model.lines)
                                   | set(model.circles) | set(model.arcs)
                                   | set(model.cubics))
                props.save_model(model, self.obj)
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type in {'X', 'DEL'}:
                counts = _delete_selection(self.obj)
                if counts is None:
                    self.report({'INFO'}, "Nessuna selezione")
                    return {'RUNNING_MODAL'}
                # chiudi il tool: la cancellazione resta un undo step pulito
                points, lines, constraints = counts
                self.report({'INFO'},
                            f"Rimossi {points} punti, {lines} linee, "
                            f"{constraints} vincoli")
                return self._finish(context, {'FINISHED'})
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                return self._finish(context, {'FINISHED'})

        return {'RUNNING_MODAL'}

    def _click(self, context, event):
        model = props.load_model(self.obj)
        eid = pick.point_under_mouse(context, event, self.obj, model)
        if eid is None:
            eid = pick.line_under_mouse(context, event, self.obj, model)
        if eid is None:
            eid = pick.circular_under_mouse(context, event, self.obj, model)
        if eid is None:
            eid = pick.cubic_under_mouse(context, event, self.obj, model)
        if event.shift:
            if eid is not None:
                model.selection.symmetric_difference_update({eid})  # toggle
        else:
            model.selection.clear()
            if eid is not None:
                model.selection.add(eid)
        props.save_model(model, self.obj)
        context.area.tag_redraw()

    def _finish(self, context, status):
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        return status


class SKETCHCAD_OT_delete_selected(bpy.types.Operator):
    bl_idname = "sketch_cad.delete_selected"
    bl_label = "Cancella selezionati"
    bl_description = (
        "Cancella le entità selezionate (a cascata: linee dei punti rimossi, "
        "punti rimasti orfani, vincoli che le riferiscono)"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def execute(self, context):
        counts = _delete_selection(context.active_object)
        if counts is None:
            self.report({'WARNING'}, "Nessuna selezione")
            return {'CANCELLED'}
        points, lines, constraints = counts
        context.area.tag_redraw()
        self.report({'INFO'},
                    f"Rimossi {points} punti, {lines} linee, {constraints} vincoli")
        return {'FINISHED'}


class SKETCHCAD_OT_toggle_construction(bpy.types.Operator):
    bl_idname = "sketch_cad.toggle_construction"
    bl_label = "Costruzione on/off"
    bl_description = (
        "Inverte il flag 'costruzione' sulle entità selezionate: le guide "
        "restano per snap e vincoli ma non formano profili"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def execute(self, context):
        obj = context.active_object
        model = props.load_model(obj)
        n = model.set_construction(model.selection)
        if n == 0:
            self.report({'WARNING'},
                        "Seleziona linee, cerchi, archi o curve da convertire")
            return {'CANCELLED'}
        props.save_model(model, obj)
        convert.rebuild_profile_mesh(obj)
        context.area.tag_redraw()
        self.report({'INFO'}, f"Costruzione invertita su {n} entità")
        return {'FINISHED'}


class SKETCHCAD_OT_trim(bpy.types.Operator):
    bl_idname = "sketch_cad.trim"
    bl_label = "Taglia (trim)"
    bl_description = (
        "Rimuove la porzione di linea, cerchio o arco cliccata, tagliando "
        "alle intersezioni con le altre entità"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Da lanciare nella viewport 3D")
            return {'CANCELLED'}
        self.obj = context.active_object
        self.trimmed = 0
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('KNIFE')
        context.workspace.status_text_set(
            "Click sulla porzione da rimuovere | Click dx / Esc: termina")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                self._click(context, event)
                return {'RUNNING_MODAL'}
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                return self._finish(context)
        return {'RUNNING_MODAL'}

    def _click(self, context, event):
        uv = pick.mouse_to_plane(context, event, self.obj)
        if uv is None:
            return
        model = props.load_model(self.obj)
        eid = pick.line_under_mouse(context, event, self.obj, model)
        if eid is None:
            eid = pick.circular_under_mouse(context, event, self.obj, model)
        if eid is None:
            return
        if trim.trim_at(model, eid, *uv):
            props.save_model(model, self.obj)
            convert.rebuild_profile_mesh(self.obj)
            self.trimmed += 1
            context.area.tag_redraw()

    def _finish(self, context):
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        if self.trimmed:
            self.report({'INFO'}, f"Rimosse {self.trimmed} porzioni")
            return {'FINISHED'}
        return {'CANCELLED'}


class SKETCHCAD_OT_split(bpy.types.Operator):
    bl_idname = "sketch_cad.split"
    bl_label = "Dividi"
    bl_description = (
        "Spezza una linea o un arco nel punto cliccato in due entità "
        "distinte con un punto condiviso (i vincoli sull'entità divisa "
        "vengono rimossi)"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Da lanciare nella viewport 3D")
            return {'CANCELLED'}
        self.obj = context.active_object
        self.split_count = 0
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('KNIFE')
        context.workspace.status_text_set(
            "Click sul punto in cui dividere una linea o un arco | "
            "Click dx / Esc: termina")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                self._click(context, event)
                return {'RUNNING_MODAL'}
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                return self._finish(context)
        return {'RUNNING_MODAL'}

    def _click(self, context, event):
        uv = pick.mouse_to_plane(context, event, self.obj)
        if uv is None:
            return
        model = props.load_model(self.obj)
        eid = pick.line_under_mouse(context, event, self.obj, model)
        if eid is None:
            eid = pick.circular_under_mouse(context, event, self.obj, model)
        if eid is None:
            return
        if eid in model.circles or eid in model.cubics:
            self.report({'WARNING'}, "Dividi vale solo per linee e archi")
            return
        if split.split_at(model, eid, *uv):
            props.save_model(model, self.obj)
            convert.rebuild_profile_mesh(self.obj)
            self.split_count += 1
            context.area.tag_redraw()

    def _finish(self, context):
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        if self.split_count:
            self.report({'INFO'}, f"Divise {self.split_count} entità")
            return {'FINISHED'}
        return {'CANCELLED'}


class SKETCHCAD_OT_mirror(bpy.types.Operator):
    bl_idname = "sketch_cad.mirror"
    bl_label = "Specchia"
    bl_description = (
        "Crea una copia speculare delle entità selezionate rispetto a un "
        "asse: seleziona le entità, lancia, poi click sulla linea-asse"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Da lanciare nella viewport 3D")
            return {'CANCELLED'}
        self.obj = context.active_object
        model = props.load_model(self.obj)
        self.selection = set(model.selection)
        if not self.selection:
            self.report({'WARNING'}, "Seleziona prima le entità da specchiare")
            return {'CANCELLED'}
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        context.workspace.status_text_set(
            "Specchia: click sulla linea-asse | Click dx / Esc: annulla")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                model = props.load_model(self.obj)
                axis = pick.line_under_mouse(context, event, self.obj, model)
                if axis is None:
                    return {'RUNNING_MODAL'}
                n = mirror_core.mirror_entities(model, axis, self.selection)
                self._finish(context)
                if n == 0:
                    self.report({'WARNING'}, "Nessuna entità specchiata")
                    return {'CANCELLED'}
                model.selection.clear()
                props.save_model(model, self.obj)
                convert.resolve_and_update(self.obj)
                self.report({'INFO'}, f"Specchiate {n} entità")
                return {'FINISHED'}
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                self._finish(context)
                return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()


class SKETCHCAD_OT_offset(bpy.types.Operator):
    bl_idname = "sketch_cad.offset"
    bl_label = "Offset profilo"
    bl_description = (
        "Crea una copia parallela del loop chiuso di linee selezionato a "
        "una distanza (positiva = esterno, negativa = interno)"
    )
    bl_options = {'REGISTER', 'UNDO'}

    distance: bpy.props.FloatProperty(name="Distanza", default=0.2,
                                      subtype='DISTANCE')

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def execute(self, context):
        obj = context.active_object
        model = props.load_model(obj)
        line_ids = {i for i in model.selection if i in model.lines}
        if not line_ids:
            self.report({'WARNING'}, "Seleziona le linee di un loop chiuso")
            return {'CANCELLED'}
        n = offset_core.offset_lines(model, line_ids, self.distance)
        if n == 0:
            self.report({'WARNING'},
                        "Le linee selezionate non formano un loop chiuso valido")
            return {'CANCELLED'}
        model.selection.clear()
        props.save_model(model, obj)
        convert.resolve_and_update(obj)
        context.area.tag_redraw()
        self.report({'INFO'}, f"Offset creato ({n} lati)")
        return {'FINISHED'}


class SKETCHCAD_OT_linear_pattern(bpy.types.Operator):
    bl_idname = "sketch_cad.linear_pattern"
    bl_label = "Serie lineare"
    bl_description = ("Ripete le entità selezionate in serie lungo un passo "
                      "(regola conteggio e passo nel pannello)")
    bl_options = {'REGISTER', 'UNDO'}

    count: bpy.props.IntProperty(name="Copie", default=3, min=2, soft_max=50)
    step_x: bpy.props.FloatProperty(name="Passo X", default=1.0, subtype='DISTANCE')
    step_y: bpy.props.FloatProperty(name="Passo Y", default=0.0, subtype='DISTANCE')

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def execute(self, context):
        obj = context.active_object
        model = props.load_model(obj)
        sel = set(model.selection)
        if not sel:
            self.report({'WARNING'}, "Seleziona prima le entità da ripetere")
            return {'CANCELLED'}
        n = pattern_core.linear_pattern(
            model, sel, (self.step_x, self.step_y), self.count)
        if n == 0:
            self.report({'WARNING'}, "Niente da ripetere")
            return {'CANCELLED'}
        model.selection.clear()
        props.save_model(model, obj)
        convert.resolve_and_update(obj)
        context.area.tag_redraw()
        self.report({'INFO'}, f"Serie lineare: {n} entità create")
        return {'FINISHED'}


class SKETCHCAD_OT_circular_pattern(bpy.types.Operator):
    bl_idname = "sketch_cad.circular_pattern"
    bl_label = "Serie circolare"
    bl_description = ("Ripete le entità selezionate attorno a un centro: "
                      "seleziona, lancia, poi click sul punto-centro")
    bl_options = {'REGISTER', 'UNDO'}

    count: bpy.props.IntProperty(name="Copie", default=6, min=2, soft_max=100)
    angle: bpy.props.FloatProperty(name="Angolo totale", default=math.radians(360),
                                   subtype='ANGLE')

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Da lanciare nella viewport 3D")
            return {'CANCELLED'}
        self.obj = context.active_object
        model = props.load_model(self.obj)
        self.selection = set(model.selection)
        if not self.selection:
            self.report({'WARNING'}, "Seleziona prima le entità da ripetere")
            return {'CANCELLED'}
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        context.workspace.status_text_set(
            "Serie circolare: click sul punto-centro | Click dx / Esc: annulla")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                model = props.load_model(self.obj)
                pid = pick.point_under_mouse(context, event, self.obj, model)
                if pid is None:
                    return {'RUNNING_MODAL'}
                center = (model.points[pid].u, model.points[pid].v)
                n = pattern_core.circular_pattern(
                    model, self.selection, center, self.count,
                    math.degrees(self.angle))
                self._finish(context)
                if n == 0:
                    self.report({'WARNING'}, "Niente da ripetere")
                    return {'CANCELLED'}
                model.selection.clear()
                props.save_model(model, self.obj)
                convert.resolve_and_update(self.obj)
                self.report({'INFO'}, f"Serie circolare: {n} entità create")
                return {'FINISHED'}
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                self._finish(context)
                return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()


class _CornerOpBase(bpy.types.Operator):
    """Modale comune di raccordo/smusso: click su un vertice tra due linee."""

    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Da lanciare nella viewport 3D")
            return {'CANCELLED'}
        self.obj = context.active_object
        self.done = 0
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        context.workspace.status_text_set(self._status() + " | Click dx / Esc: termina")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                self._click(context, event)
                return {'RUNNING_MODAL'}
            if event.type in {'RIGHTMOUSE', 'ESC'}:
                context.window.cursor_modal_restore()
                context.workspace.status_text_set(None)
                context.area.tag_redraw()
                return {'FINISHED'} if self.done else {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _click(self, context, event):
        model = props.load_model(self.obj)
        pid = pick.point_under_mouse(context, event, self.obj, model)
        if pid is None:
            return
        if self._apply(model, pid):
            props.save_model(model, self.obj)
            convert.resolve_and_update(self.obj)
            self.done += 1
            context.area.tag_redraw()
        else:
            self.report({'WARNING'}, "Vertice non valido (servono due linee, "
                                     "valore compatibile coi lati)")


class SKETCHCAD_OT_fillet(_CornerOpBase):
    bl_idname = "sketch_cad.fillet"
    bl_label = "Raccordo"
    bl_description = ("Raccorda l'angolo tra due linee con un arco tangente: "
                      "click sul vertice condiviso")

    radius: bpy.props.FloatProperty(name="Raggio", default=0.3, min=0.0,
                                    subtype='DISTANCE')

    def _status(self):
        return f"Raccordo r={self.radius:.3g}: click sul vertice"

    def _apply(self, model, pid):
        return fillet_core.fillet_corner(model, pid, self.radius)


class SKETCHCAD_OT_chamfer(_CornerOpBase):
    bl_idname = "sketch_cad.chamfer"
    bl_label = "Smusso"
    bl_description = ("Smussa l'angolo tra due linee con un segmento: "
                      "click sul vertice condiviso")

    distance: bpy.props.FloatProperty(name="Distanza", default=0.3, min=0.0,
                                      subtype='DISTANCE')

    def _status(self):
        return f"Smusso d={self.distance:.3g}: click sul vertice"

    def _apply(self, model, pid):
        return fillet_core.chamfer_corner(model, pid, self.distance)


class SKETCHCAD_OT_move_point(bpy.types.Operator):
    bl_idname = "sketch_cad.move_point"
    bl_label = "Muovi punto"
    bl_description = (
        "Trascina un punto dello sketch: i vincoli vengono risolti in tempo "
        "reale e la geometria segue"
    )
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.sketch_cad.is_sketch

    def invoke(self, context, event):
        if context.area is None or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Da lanciare nella viewport 3D")
            return {'CANCELLED'}
        self.obj = context.active_object
        self.initial = props.load_model(self.obj)  # snapshot per Esc
        self.dragging_pid = None
        self.snap_target = None  # ('POINT', pid) | ('MID', line_id)
        self.moved = False
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('SCROLL_XY')
        context.workspace.status_text_set(
            "Click su un punto e trascina (con aggancio a punti e punti medi) | "
            "Rilascia: conferma | Esc: annulla")
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}

        if event.type == 'MOUSEMOVE' and self.dragging_pid is not None:
            target = pick.mouse_to_plane(context, event, self.obj)
            if target is not None:
                target = self._apply_snap(context, event, target)
                self._move_to(context, target)
            return {'RUNNING_MODAL'}

        if event.type == 'LEFTMOUSE':
            if event.value == 'PRESS' and self.dragging_pid is None:
                model = props.load_model(self.obj)
                self.dragging_pid = pick.point_under_mouse(
                    context, event, self.obj, model)
                return {'RUNNING_MODAL'}
            if event.value == 'RELEASE' and self.dragging_pid is not None:
                self._commit_snap_constraint(context)
                return self._finish(context, restore=False)

        if event.value == 'PRESS' and event.type in {'RIGHTMOUSE', 'ESC'}:
            return self._finish(context, restore=self.moved)

        return {'RUNNING_MODAL'}

    def _apply_snap(self, context, event, target):
        """Magnetismo CAD completo; ricorda il bersaglio per i vincoli
        da creare al rilascio."""
        self.snap_target = None
        model = props.load_model(self.obj)
        # le entità incidenti al punto trascinato si muovono con lui:
        # agganciarle sarebbe instabile
        incident = {line.id for line in model.lines.values()
                    if self.dragging_pid in (line.a, line.b)}
        incident |= {c.id for c in model.circles.values()
                     if self.dragging_pid == c.center}
        incident |= {a.id for a in model.arcs.values()
                     if self.dragging_pid in (a.center, a.start, a.end)}
        result = pick.snap_position(
            context, event, self.obj, model,
            exclude_points={self.dragging_pid}, exclude_entities=incident,
            grid=event.ctrl)
        if result is None or result.kind is None:
            return target
        if result.kind == snap_core.POINT:
            self.snap_target = (snap_core.POINT, result.point_id)
        elif result.targets:
            self.snap_target = (result.kind, result.targets)
        return result.co

    def _commit_snap_constraint(self, context):
        """Rilascio su uno snap: aggancio con vincoli veri (stile CAD)."""
        if self.snap_target is None or not self.moved or not solver.available():
            return
        kind, payload = self.snap_target
        model = props.load_model(self.obj)
        before = set(model.constraints)
        if kind == snap_core.POINT:
            try:
                model.add_constraint(C.COINCIDENT, self.dragging_pid, payload)
            except (KeyError, ValueError):
                return
            label = C.LABELS[C.COINCIDENT]
        else:
            snap_core.apply_constraints(model, self.dragging_pid, kind, payload)
            label = snap_core.LABELS.get(kind, kind)
        new_cids = set(model.constraints) - before
        if not new_cids:
            return
        props.save_model(model, self.obj)
        result = convert.resolve_and_update(self.obj)
        if not result.ok:
            for cid in new_cids:
                model.remove_constraint(cid)
            props.save_model(model, self.obj)
            self.report({'WARNING'}, f"Aggancio rifiutato: {result.message}")
            return
        self.report({'INFO'}, f"Aggancio: {label} ({len(new_cids)} vincoli)")

    def _move_to(self, context, target):
        """Porta il punto trascinato verso target rispettando i vincoli.

        Se il solver rifiuta (es. drag oltre una distanza fissa) i props
        restano all'ultima soluzione valida: il punto "resiste".
        """
        if solver.available():
            result = convert.resolve_and_update(
                self.obj, dragged={self.dragging_pid: target})
            self.moved = self.moved or result.ok
        else:
            model = props.load_model(self.obj)
            if model.constraints:
                return  # senza solver non posso rispettare i vincoli: non muovo
            point = model.points[self.dragging_pid]
            point.u, point.v = target
            props.save_model(model, self.obj)
            convert.rebuild_profile_mesh(self.obj)
            self.moved = True
        context.area.tag_redraw()

    def _finish(self, context, *, restore):
        if restore:
            props.save_model(self.initial, self.obj)
            convert.rebuild_profile_mesh(self.obj)
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        if self.moved and not restore:
            return {'FINISHED'}
        return {'CANCELLED'}


_classes = (
    SKETCHCAD_OT_select,
    SKETCHCAD_OT_delete_selected,
    SKETCHCAD_OT_toggle_construction,
    SKETCHCAD_OT_trim,
    SKETCHCAD_OT_split,
    SKETCHCAD_OT_fillet,
    SKETCHCAD_OT_chamfer,
    SKETCHCAD_OT_mirror,
    SKETCHCAD_OT_offset,
    SKETCHCAD_OT_linear_pattern,
    SKETCHCAD_OT_circular_pattern,
    SKETCHCAD_OT_move_point,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)

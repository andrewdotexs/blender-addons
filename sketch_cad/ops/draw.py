"""Tool modali di disegno sullo sketch attivo."""

import math

import bpy
import gpu
from mathutils import Vector

from .. import convert, overlay, pick, props
from ..core import geom, solver
from ..core import snap as snap_core

SNAP_PX = 12.0  # raggio di aggancio dello snap, in pixel


def _apply_snap_result(op, result):
    """Copia un pick.SnapResult negli attributi di stato del tool."""
    if result is None:
        op.preview_co = None
        op.snap_pid = None
        op.snap_kind = None
        op.snap_targets = None
    else:
        op.preview_co = result.co
        op.snap_pid = result.point_id
        op.snap_kind = result.kind
        op.snap_targets = result.targets


def _snap_suffix(op):
    """Suffisso per lo status bar col tipo di snap attivo."""
    kind = getattr(op, 'snap_kind', None)
    if kind is not None:
        return f"  —  Snap: {snap_core.LABELS.get(kind, kind)}"
    return ""


def _construction_suffix(op):
    """Suffisso per lo status bar quando si disegna geometria di costruzione."""
    if getattr(op, 'construction', False):
        return "  —  COSTRUZIONE"
    return ""


def _place_snapped_point(op):
    """Punto per la posizione corrente: riusa il punto agganciato oppure ne
    crea uno nuovo con i vincoli automatici dello snap."""
    if op.snap_pid is not None:
        return op.snap_pid
    pid = op.model.add_point(*op.preview_co)
    if op.snap_targets and solver.available():
        snap_core.apply_constraints(op.model, pid, op.snap_kind, op.snap_targets)
    return pid


def _draw_snap_marker(current, kind):
    if kind == snap_core.POINT:
        overlay.draw_points([current], overlay.COL_SNAP, 11.0)
    elif kind == snap_core.INTERSECTION:
        overlay.draw_points([current], overlay.COL_SELECTED, 10.0)
    elif kind in (snap_core.MID, snap_core.ARC_MID, snap_core.QUADRANT):
        overlay.draw_points([current], overlay.COL_DIM, 9.0)
    elif kind in (snap_core.EDGE, snap_core.ON_CIRCLE):
        overlay.draw_points([current], overlay.COL_DIM, 6.5)
    elif kind == snap_core.GRID:
        overlay.draw_points([current], overlay.COL_LABEL, 7.0)
    else:
        overlay.draw_points([current], overlay.COL_RUBBER, 5.0)


class SKETCHCAD_OT_draw_line(bpy.types.Operator):
    bl_idname = "sketch_cad.draw_line"
    bl_label = "Disegna linee"
    bl_description = (
        "Disegna una polilinea sullo sketch attivo: click per aggiungere punti, "
        "click sul punto iniziale per chiudere, click destro/Invio/Esc per terminare"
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
        self.model = props.load_model(self.obj)
        self.first_pid = None    # primo punto della polilinea corrente
        self.prev_pid = None     # ultimo punto fissato
        self.preview_co = None   # (u, v) sotto il mouse
        self.snap_pid = None     # punto esistente agganciato
        self.snap_kind = None    # tipo di snap attivo (core.snap)
        self.snap_targets = None  # entità per i vincoli automatici
        self.lines_added = 0
        self.construction = False

        self._handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_preview, (self,), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        self._update_status(context)
        self._update_preview(context, event)
        return {'RUNNING_MODAL'}

    def _update_status(self, context):
        text = ("Click: aggiungi punto | click sul punto iniziale: chiudi "
                "profilo | C: costruzione | Ctrl: griglia | "
                "Click dx / Invio / Esc: termina")
        context.workspace.status_text_set(
            text + _construction_suffix(self) + _snap_suffix(self))

    def modal(self, context, event):
        # Navigazione viewport sempre libera
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}

        if event.type == 'MOUSEMOVE':
            self._update_preview(context, event)
            return {'RUNNING_MODAL'}

        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                if self._place_point():
                    return self._finish(context)
                context.area.tag_redraw()
                return {'RUNNING_MODAL'}
            if event.type == 'C':
                self.construction = not self.construction
                self._update_status(context)
                return {'RUNNING_MODAL'}
            if event.type in {'RIGHTMOUSE', 'ESC', 'RET', 'NUMPAD_ENTER'}:
                return self._finish(context)

        return {'RUNNING_MODAL'}

    def _update_preview(self, context, event):
        _apply_snap_result(self, pick.snap_position(
            context, event, self.obj, self.model,
            max_px=SNAP_PX, grid=event.ctrl))
        self._update_status(context)
        context.area.tag_redraw()

    def _place_point(self):
        """Fissa un punto; ritorna True se la polilinea va chiusa qui."""
        if self.preview_co is None:
            return False
        # lo snap non è solo magnetismo: il punto nuovo resta legato alle
        # entità agganciate (midpoint, intersezione, su linea/cerchio)
        pid = _place_snapped_point(self)

        if self.prev_pid is not None and pid != self.prev_pid:
            before = len(self.model.lines)
            self.model.add_line(self.prev_pid, pid,
                                construction=self.construction)
            if len(self.model.lines) > before:
                self.lines_added += 1
                # I punti pending diventano persistenti solo qui, insieme
                # alla loro prima linea: niente punti orfani su Esc.
                props.save_model(self.model, self.obj)

        if self.first_pid is None:
            self.first_pid = pid
        elif pid == self.first_pid and self.lines_added > 0:
            return True  # profilo chiuso sul punto di partenza

        self.prev_pid = pid
        return False

    def _finish(self, context):
        bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        if self.lines_added:
            # La mesh-profilo segue sempre lo sketch; il resolve fa entrare
            # subito nel sistema gli eventuali vincoli di snap creati.
            if solver.available():
                convert.resolve_and_update(self.obj)
            else:
                convert.rebuild_profile_mesh(self.obj)
            self.report({'INFO'}, f"Aggiunti {self.lines_added} segmenti")
            return {'FINISHED'}
        return {'CANCELLED'}


def _draw_preview(op):
    """Rubber band e marker di snap del tool attivo."""
    if op.preview_co is None:
        return
    mw = op.obj.matrix_world
    current = mw @ Vector((op.preview_co[0], op.preview_co[1], 0.0))

    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')

    if op.prev_pid is not None:
        p = op.model.points[op.prev_pid]
        prev = mw @ Vector((p.u, p.v, 0.0))
        overlay.draw_lines([prev, current], overlay.COL_RUBBER, 1.5)

    _draw_snap_marker(current, getattr(op, 'snap_kind', None))

    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.blend_set('NONE')


class SKETCHCAD_OT_draw_circle(bpy.types.Operator):
    bl_idname = "sketch_cad.draw_circle"
    bl_label = "Disegna cerchio"
    bl_description = (
        "Cerchio per centro e raggio: click per il centro, click per il "
        "raggio; click destro/Invio/Esc per terminare"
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
        self.model = props.load_model(self.obj)
        self.center_pid = None
        self.preview_co = None
        self.snap_pid = None
        self.snap_kind = None
        self.snap_targets = None
        self.created = 0
        self.construction = False
        self._handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_circle_preview, (self,), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        self._set_status(context)
        self._update_preview(context, event)
        return {'RUNNING_MODAL'}

    def _set_status(self, context):
        stage = "raggio" if self.center_pid is not None else "centro"
        context.workspace.status_text_set(
            f"Click: {stage} | C: costruzione | Click dx / Invio / Esc: "
            f"termina" + _construction_suffix(self) + _snap_suffix(self))

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            self._update_preview(context, event)
            return {'RUNNING_MODAL'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                self._click(context)
                return {'RUNNING_MODAL'}
            if event.type == 'C':
                self.construction = not self.construction
                self._set_status(context)
                return {'RUNNING_MODAL'}
            if event.type in {'RIGHTMOUSE', 'ESC', 'RET', 'NUMPAD_ENTER'}:
                return self._finish(context)
        return {'RUNNING_MODAL'}

    def _update_preview(self, context, event):
        if self.center_pid is None:
            _apply_snap_result(self, pick.snap_position(
                context, event, self.obj, self.model,
                max_px=SNAP_PX, grid=event.ctrl))
        else:
            # raggio: magnetismo della posizione, niente riuso/vincoli
            result = pick.snap_position(
                context, event, self.obj, self.model,
                max_px=SNAP_PX, grid=event.ctrl,
                exclude_points={self.center_pid})
            self.preview_co = result.co if result is not None else None
            self.snap_pid = None
            self.snap_kind = result.kind if result is not None else None
            self.snap_targets = None
        context.area.tag_redraw()

    def _click(self, context):
        if self.preview_co is None:
            return
        if self.center_pid is None:
            self.center_pid = _place_snapped_point(self)
            self._set_status(context)
            return
        center = self.model.points[self.center_pid]
        radius = math.hypot(self.preview_co[0] - center.u,
                            self.preview_co[1] - center.v)
        if radius < 1e-9:
            return
        self.model.add_circle(self.center_pid, radius,
                              construction=self.construction)
        props.save_model(self.model, self.obj)
        convert.rebuild_profile_mesh(self.obj)
        self.created += 1
        self.center_pid = None
        self._set_status(context)
        context.area.tag_redraw()

    def _finish(self, context):
        bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        if self.created:
            self.report({'INFO'}, f"Creati {self.created} cerchi")
            return {'FINISHED'}
        return {'CANCELLED'}


def _draw_circle_preview(op):
    if op.preview_co is None:
        return
    mw = op.obj.matrix_world
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    current = mw @ Vector((op.preview_co[0], op.preview_co[1], 0.0))
    if op.center_pid is None:
        _draw_snap_marker(current, op.snap_kind)
    else:
        center = op.model.points[op.center_pid]
        radius = math.hypot(op.preview_co[0] - center.u, op.preview_co[1] - center.v)
        if radius > 1e-9:
            pts = geom.circle_points((center.u, center.v), radius, 48)
            coords = []
            for i in range(len(pts)):
                a, b = pts[i], pts[(i + 1) % len(pts)]
                coords.append(mw @ Vector((a[0], a[1], 0.0)))
                coords.append(mw @ Vector((b[0], b[1], 0.0)))
            overlay.draw_lines(coords, overlay.COL_RUBBER, 1.5)
        overlay.draw_points([mw @ Vector((center.u, center.v, 0.0))],
                            overlay.COL_RUBBER, 6.0)
        _draw_snap_marker(current, op.snap_kind)
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.blend_set('NONE')


class SKETCHCAD_OT_draw_arc(bpy.types.Operator):
    bl_idname = "sketch_cad.draw_arc"
    bl_label = "Disegna arco"
    bl_description = (
        "Arco per centro, inizio e fine (senso antiorario): tre click; "
        "Esc annulla l'arco corrente, click destro/Invio termina"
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
        self.model = props.load_model(self.obj)
        self.center_pid = None
        self.start_pid = None
        self.preview_co = None
        self.snap_pid = None
        self.snap_kind = None
        self.snap_targets = None
        self.created = 0
        self.construction = False
        self._handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_arc_preview, (self,), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        self._set_status(context)
        self._update_preview(context, event)
        return {'RUNNING_MODAL'}

    def _set_status(self, context):
        if self.center_pid is None:
            msg = "Click: centro dell'arco"
        elif self.start_pid is None:
            msg = "Click: punto iniziale (definisce il raggio)"
        else:
            msg = "Click: punto finale (antiorario)"
        context.workspace.status_text_set(
            f"{msg} | C: costruzione | Esc: annulla arco | "
            f"Click dx / Invio: termina"
            + _construction_suffix(self) + _snap_suffix(self))

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            self._update_preview(context, event)
            return {'RUNNING_MODAL'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                self._click(context, event)
                return {'RUNNING_MODAL'}
            if event.type == 'C':
                self.construction = not self.construction
                self._set_status(context)
                return {'RUNNING_MODAL'}
            if event.type == 'ESC':
                if self.center_pid is not None:
                    # annulla l'arco in corso (scarta i punti pending)
                    self.model = props.load_model(self.obj)
                    self.center_pid = None
                    self.start_pid = None
                    self._set_status(context)
                    context.area.tag_redraw()
                    return {'RUNNING_MODAL'}
                return self._finish(context)
            if event.type in {'RIGHTMOUSE', 'RET', 'NUMPAD_ENTER'}:
                return self._finish(context)
        return {'RUNNING_MODAL'}

    def _update_preview(self, context, event):
        if self.start_pid is None:
            exclude = {self.center_pid} if self.center_pid is not None else None
            _apply_snap_result(self, pick.snap_position(
                context, event, self.obj, self.model,
                max_px=SNAP_PX, grid=event.ctrl, exclude_points=exclude))
        else:
            # end: candidato snap valido solo se vicino al cerchio guida
            # (il solver poi impone la coerenza esatta dell'arco)
            self.preview_co = pick.mouse_to_plane(context, event, self.obj)
            self.snap_pid = None
            self.snap_kind = None
            self.snap_targets = None
            if self.preview_co is not None:
                candidate = pick.point_under_mouse(
                    context, event, self.obj, self.model, SNAP_PX)
                if candidate is not None and solver.available():
                    center = self.model.points[self.center_pid]
                    start = self.model.points[self.start_pid]
                    radius = math.hypot(start.u - center.u, start.v - center.v)
                    p = self.model.points[candidate]
                    if abs(math.hypot(p.u - center.u, p.v - center.v) - radius) <= 0.1 * radius:
                        self.snap_pid = candidate
                        self.snap_kind = snap_core.POINT
                        self.preview_co = (p.u, p.v)
        context.area.tag_redraw()

    def _click(self, context, event):
        if self.preview_co is None:
            return
        if self.center_pid is None:
            self.center_pid = _place_snapped_point(self)
        elif self.start_pid is None:
            pid = _place_snapped_point(self)
            center = self.model.points[self.center_pid]
            start = self.model.points[pid]
            if pid == self.center_pid or math.hypot(
                    start.u - center.u, start.v - center.v) < 1e-9:
                return
            self.start_pid = pid
        else:
            end_pid = self._end_point()
            if end_pid is None:
                return
            self.model.add_arc(self.center_pid, self.start_pid, end_pid,
                               construction=self.construction)
            props.save_model(self.model, self.obj)
            if solver.available():
                convert.resolve_and_update(self.obj)
                self.model = props.load_model(self.obj)
            else:
                convert.rebuild_profile_mesh(self.obj)
            self.created += 1
            self.center_pid = None
            self.start_pid = None
        self._set_status(context)
        context.area.tag_redraw()

    def _end_point(self):
        """Punto finale: snap coerente oppure proiezione sul cerchio guida."""
        if self.snap_pid is not None and self.snap_pid not in (
                self.center_pid, self.start_pid):
            return self.snap_pid
        center = self.model.points[self.center_pid]
        start = self.model.points[self.start_pid]
        radius = math.hypot(start.u - center.u, start.v - center.v)
        angle = math.atan2(self.preview_co[1] - center.v,
                           self.preview_co[0] - center.u)
        end_co = (center.u + radius * math.cos(angle),
                  center.v + radius * math.sin(angle))
        sweep = geom.arc_sweep((center.u, center.v), (start.u, start.v), end_co)
        if sweep < 1e-6:
            return None  # end coincidente con start
        return self.model.add_point(*end_co)

    def _finish(self, context):
        bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        if self.created:
            self.report({'INFO'}, f"Creati {self.created} archi")
            return {'FINISHED'}
        return {'CANCELLED'}


def _draw_arc_preview(op):
    if op.preview_co is None:
        return
    mw = op.obj.matrix_world
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    current = mw @ Vector((op.preview_co[0], op.preview_co[1], 0.0))

    def world_polyline(pts, closed=False):
        coords = []
        n = len(pts)
        last = n if closed else n - 1
        for i in range(last):
            a, b = pts[i], pts[(i + 1) % n]
            coords.append(mw @ Vector((a[0], a[1], 0.0)))
            coords.append(mw @ Vector((b[0], b[1], 0.0)))
        return coords

    if op.center_pid is None:
        _draw_snap_marker(current, op.snap_kind)
    else:
        center = op.model.points[op.center_pid]
        center_world = mw @ Vector((center.u, center.v, 0.0))
        overlay.draw_points([center_world], overlay.COL_RUBBER, 6.0)
        if op.start_pid is None:
            overlay.draw_lines([center_world, current], overlay.COL_RUBBER, 1.0)
            _draw_snap_marker(current, op.snap_kind)
        else:
            start = op.model.points[op.start_pid]
            radius = math.hypot(start.u - center.u, start.v - center.v)
            guide = geom.circle_points((center.u, center.v), radius, 48)
            overlay.draw_lines(world_polyline(guide, closed=True),
                               (*overlay.COL_RUBBER[:3], 0.25), 1.0)
            angle = math.atan2(op.preview_co[1] - center.v,
                               op.preview_co[0] - center.u)
            end_co = (center.u + radius * math.cos(angle),
                      center.v + radius * math.sin(angle))
            arc_pts = geom.arc_points((center.u, center.v),
                                      (start.u, start.v), end_co)
            overlay.draw_lines(world_polyline(arc_pts), overlay.COL_RUBBER, 2.0)
            end_world = mw @ Vector((end_co[0], end_co[1], 0.0))
            _draw_snap_marker(end_world, op.snap_kind)
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.blend_set('NONE')


class SKETCHCAD_OT_draw_cubic(bpy.types.Operator):
    bl_idname = "sketch_cad.draw_cubic"
    bl_label = "Disegna curva"
    bl_description = (
        "Curva di Bézier in quattro click: inizio, fine, poi le due "
        "maniglie; Esc annulla la curva corrente, click destro/Invio termina"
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
        self.model = props.load_model(self.obj)
        self.placed = []  # pid in ordine: p1, p2, c1 (c2 chiude)
        self.preview_co = None
        self.snap_pid = None
        self.snap_kind = None
        self.snap_targets = None
        self.created = 0
        self.construction = False
        self._handle = bpy.types.SpaceView3D.draw_handler_add(
            _draw_cubic_preview, (self,), 'WINDOW', 'POST_VIEW')
        context.window_manager.modal_handler_add(self)
        context.window.cursor_modal_set('CROSSHAIR')
        self._set_status(context)
        self._update_preview(context, event)
        return {'RUNNING_MODAL'}

    def _set_status(self, context):
        stage = ("Click: inizio della curva", "Click: fine della curva",
                 "Click: maniglia dell'inizio", "Click: maniglia della fine")
        context.workspace.status_text_set(
            f"{stage[len(self.placed)]} | C: costruzione | Esc: annulla curva | "
            f"Click dx / Invio: termina"
            + _construction_suffix(self) + _snap_suffix(self))

    def modal(self, context, event):
        if event.type in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            self._update_preview(context, event)
            return {'RUNNING_MODAL'}
        if event.value == 'PRESS':
            if event.type == 'LEFTMOUSE':
                self._click(context)
                return {'RUNNING_MODAL'}
            if event.type == 'C':
                self.construction = not self.construction
                self._set_status(context)
                return {'RUNNING_MODAL'}
            if event.type == 'ESC':
                if self.placed:
                    # annulla la curva in corso (scarta i punti pending)
                    self.model = props.load_model(self.obj)
                    self.placed = []
                    self._set_status(context)
                    context.area.tag_redraw()
                    return {'RUNNING_MODAL'}
                return self._finish(context)
            if event.type in {'RIGHTMOUSE', 'RET', 'NUMPAD_ENTER'}:
                return self._finish(context)
        return {'RUNNING_MODAL'}

    def _update_preview(self, context, event):
        _apply_snap_result(self, pick.snap_position(
            context, event, self.obj, self.model,
            max_px=SNAP_PX, grid=event.ctrl,
            exclude_points=set(self.placed) or None))
        self._set_status(context)
        context.area.tag_redraw()

    def _click(self, context):
        if self.preview_co is None:
            return
        pid = _place_snapped_point(self)
        if pid in self.placed:
            return
        self.placed.append(pid)
        if len(self.placed) == 4:
            p1, p2, c1, c2 = self.placed
            try:
                self.model.add_cubic(p1, c1, c2, p2,
                                     construction=self.construction)
            except (KeyError, ValueError):
                self.model = props.load_model(self.obj)
            else:
                props.save_model(self.model, self.obj)
                if solver.available():
                    convert.resolve_and_update(self.obj)
                    self.model = props.load_model(self.obj)
                else:
                    convert.rebuild_profile_mesh(self.obj)
                self.created += 1
            self.placed = []
        self._set_status(context)
        context.area.tag_redraw()

    def _finish(self, context):
        bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
        context.window.cursor_modal_restore()
        context.workspace.status_text_set(None)
        context.area.tag_redraw()
        if self.created:
            self.report({'INFO'}, f"Create {self.created} curve")
            return {'FINISHED'}
        return {'CANCELLED'}


def _draw_cubic_preview(op):
    if op.preview_co is None:
        return
    mw = op.obj.matrix_world
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    current = mw @ Vector((op.preview_co[0], op.preview_co[1], 0.0))

    def world(co):
        return mw @ Vector((co[0], co[1], 0.0))

    def polyline(pts):
        coords = []
        for a, b in zip(pts, pts[1:]):
            coords.append(world(a))
            coords.append(world(b))
        return coords

    placed = [op.model.points[pid] for pid in op.placed]
    coords2d = [(p.u, p.v) for p in placed]
    mouse2d = op.preview_co

    if len(coords2d) == 1:
        # elastico inizio → mouse
        overlay.draw_lines([world(coords2d[0]), current], overlay.COL_RUBBER, 1.5)
    elif len(coords2d) == 2:
        # il mouse è la maniglia dell'inizio
        p1, p2 = coords2d
        curve = geom.cubic_points(p1, mouse2d, p2, p2)
        overlay.draw_lines(polyline(curve), overlay.COL_RUBBER, 1.5)
        overlay.draw_lines([world(p1), current], (*overlay.COL_DIM[:3], 0.5), 1.0)
    elif len(coords2d) == 3:
        # il mouse è la maniglia della fine
        p1, p2, c1 = coords2d
        curve = geom.cubic_points(p1, c1, mouse2d, p2)
        overlay.draw_lines(polyline(curve), overlay.COL_RUBBER, 1.5)
        overlay.draw_lines([world(p1), world(c1)], (*overlay.COL_DIM[:3], 0.5), 1.0)
        overlay.draw_lines([world(p2), current], (*overlay.COL_DIM[:3], 0.5), 1.0)

    if coords2d:
        overlay.draw_points([world(c) for c in coords2d], overlay.COL_RUBBER, 6.0)
    _draw_snap_marker(current, op.snap_kind)
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.blend_set('NONE')


_classes = (
    SKETCHCAD_OT_draw_line,
    SKETCHCAD_OT_draw_circle,
    SKETCHCAD_OT_draw_arc,
    SKETCHCAD_OT_draw_cubic,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)

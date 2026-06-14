"""Persistenza nel .blend: PropertyGroup su Object e sync col modello core.

I PropertyGroup sono lo storage (salvato nel .blend, integrato con l'undo);
SketchModel è la rappresentazione runtime su cui lavorano operatori e solver.
load_model/save_model fanno la conversione completa.
"""

import contextlib
import math

import bpy

from .core import expr
from .core.constraints import ANGLE, DISTANCE, RADIUS, Constraint
from .core.model import Arc, Circle, Cubic, Line, Point, SketchModel

# True mentre scriviamo noi stessi nelle collection (save_model, refresh
# dei parametri): gli update callback non devono reagire.
_suspend_updates = False


@contextlib.contextmanager
def suspended_updates():
    """Sospende gli update callback per le scritture interne."""
    global _suspend_updates
    previous = _suspend_updates
    _suspend_updates = True
    try:
        yield
    finally:
        _suspend_updates = previous


def _on_constraint_value_update(self, context):
    """L'utente ha cambiato il valore di un vincolo dal pannello: re-solve.

    Se il nuovo valore rende il sistema irrisolvibile la geometria resta
    all'ultima soluzione valida (il valore mostrato non viene ripristinato:
    l'utente vede che la geometria non segue e corregge).
    """
    if _suspend_updates:
        return
    obj = self.id_data
    if obj is None or not obj.sketch_cad.is_sketch:
        return
    from . import convert  # import locale: convert importa già props
    convert.resolve_and_update(obj)


def _on_param_update(self, context):
    """Un parametro è cambiato (valore o espressione): ricalcola e propaga."""
    if _suspend_updates:
        return
    scene = self.id_data
    if scene is None:
        return
    refresh_and_resolve(scene)


def _on_profile_update(self, context):
    """Altezza/esclusione di un profilo cambiata: rigenera la mesh-profilo
    (la mesh estrusa segue via depsgraph)."""
    if _suspend_updates:
        return
    obj = self.id_data
    if obj is None or not obj.sketch_cad.is_sketch:
        return
    from . import convert
    convert.rebuild_profile_mesh(obj)


class SketchProfileProp(bpy.types.PropertyGroup):
    signature: bpy.props.StringProperty()  # firma = insieme dei lati del profilo
    height: bpy.props.FloatProperty(
        default=0.2, subtype='DISTANCE', update=_on_profile_update)
    excluded: bpy.props.BoolProperty(default=False, update=_on_profile_update)


class SketchParamProp(bpy.types.PropertyGroup):
    # il nome del parametro è la property built-in `name`
    value: bpy.props.FloatProperty(default=1.0, update=_on_param_update)
    # espressione del parametro derivato ("" = valore diretto)
    expression: bpy.props.StringProperty(update=_on_param_update)


def raw_parameters(scene) -> dict[str, tuple[float, str]]:
    """Tabella grezza {nome: (valore_cache, espressione)} della scena."""
    return {p.name: (p.value, p.expression) for p in scene.sketch_cad_params}


def scene_parameters(scene) -> dict[str, float]:
    """Dizionario {nome: valore} con le espressioni già risolte."""
    values, _errors = expr.resolve_parameters(raw_parameters(scene))
    return values


def refresh_parameters(scene) -> dict[str, str]:
    """Ricalcola i parametri derivati scrivendone i valori nei props.

    Ritorna {nome: errore} per i parametri non valutabili (restano alla
    cache).
    """
    values, errors = expr.resolve_parameters(raw_parameters(scene))
    with suspended_updates():
        for p in scene.sketch_cad_params:
            if p.expression and p.name in values:
                p.value = values[p.name]
    return errors


def refresh_and_resolve(scene) -> dict[str, str]:
    """Ricalcola i parametri e ri-risolve gli sketch che ne usano qualcuno."""
    errors = refresh_parameters(scene)
    from . import convert  # import locale: convert importa già props
    for obj in scene.objects:
        if not obj.sketch_cad.is_sketch:
            continue
        if any(c.param for c in obj.sketch_cad.constraints):
            convert.resolve_and_update(obj)
    return errors


class SketchPointProp(bpy.types.PropertyGroup):
    id: bpy.props.IntProperty()
    co: bpy.props.FloatVectorProperty(size=2)
    selected: bpy.props.BoolProperty(default=False)


class SketchLineProp(bpy.types.PropertyGroup):
    id: bpy.props.IntProperty()
    a: bpy.props.IntProperty()
    b: bpy.props.IntProperty()
    selected: bpy.props.BoolProperty(default=False)
    construction: bpy.props.BoolProperty(default=False)


class SketchCircleProp(bpy.types.PropertyGroup):
    id: bpy.props.IntProperty()
    center: bpy.props.IntProperty()
    radius: bpy.props.FloatProperty()
    selected: bpy.props.BoolProperty(default=False)
    construction: bpy.props.BoolProperty(default=False)


class SketchArcProp(bpy.types.PropertyGroup):
    id: bpy.props.IntProperty()
    center: bpy.props.IntProperty()
    start: bpy.props.IntProperty()
    end: bpy.props.IntProperty()
    selected: bpy.props.BoolProperty(default=False)
    construction: bpy.props.BoolProperty(default=False)


class SketchCubicProp(bpy.types.PropertyGroup):
    id: bpy.props.IntProperty()
    p1: bpy.props.IntProperty()
    c1: bpy.props.IntProperty()
    c2: bpy.props.IntProperty()
    p2: bpy.props.IntProperty()
    selected: bpy.props.BoolProperty(default=False)
    construction: bpy.props.BoolProperty(default=False)


class SketchConstraintProp(bpy.types.PropertyGroup):
    id: bpy.props.IntProperty()
    type: bpy.props.StringProperty()
    a: bpy.props.IntProperty()
    b: bpy.props.IntProperty()
    value: bpy.props.FloatProperty(
        min=0.0, subtype='DISTANCE', update=_on_constraint_value_update)
    # l'angolo viaggia in radianti nei props (subtype ANGLE → UI in gradi),
    # in gradi nel core (convenzione SolveSpace)
    value_angle: bpy.props.FloatProperty(
        subtype='ANGLE', update=_on_constraint_value_update)
    offset: bpy.props.FloatProperty(default=0.3)  # posizione linea di quota
    param: bpy.props.StringProperty()  # nome del parametro legato ("" = nessuno)
    c: bpy.props.IntProperty()  # terzo riferimento (asse) per SYMMETRIC


class SketchCadObjectData(bpy.types.PropertyGroup):
    is_sketch: bpy.props.BoolProperty(default=False)
    schema_version: bpy.props.IntProperty(default=1)
    next_id: bpy.props.IntProperty(default=1)
    # mesh su cui lo sketch è stato creato (Sketch su faccia): bersaglio
    # di default per le operazioni booleane
    target_object: bpy.props.PointerProperty(type=bpy.types.Object)
    points: bpy.props.CollectionProperty(type=SketchPointProp)
    lines: bpy.props.CollectionProperty(type=SketchLineProp)
    circles: bpy.props.CollectionProperty(type=SketchCircleProp)
    arcs: bpy.props.CollectionProperty(type=SketchArcProp)
    cubics: bpy.props.CollectionProperty(type=SketchCubicProp)
    constraints: bpy.props.CollectionProperty(type=SketchConstraintProp)
    # profili chiusi correnti (altezza per-profilo, escludibili); sincronizzati
    # da convert.sync_profiles a ogni rebuild della mesh-profilo
    profiles: bpy.props.CollectionProperty(type=SketchProfileProp)
    default_height: bpy.props.FloatProperty(
        default=0.2, subtype='DISTANCE',
        description="Altezza di estrusione dei profili senza override")


def load_model(obj) -> SketchModel:
    data = obj.sketch_cad
    model = SketchModel()
    for p in data.points:
        model.points[p.id] = Point(p.id, p.co[0], p.co[1])
        if p.selected:
            model.selection.add(p.id)
    for line in data.lines:
        model.lines[line.id] = Line(line.id, line.a, line.b,
                                    construction=line.construction)
        if line.selected:
            model.selection.add(line.id)
    for circle in data.circles:
        model.circles[circle.id] = Circle(circle.id, circle.center, circle.radius,
                                          construction=circle.construction)
        if circle.selected:
            model.selection.add(circle.id)
    for arc in data.arcs:
        model.arcs[arc.id] = Arc(arc.id, arc.center, arc.start, arc.end,
                                 construction=arc.construction)
        if arc.selected:
            model.selection.add(arc.id)
    for cubic in data.cubics:
        model.cubics[cubic.id] = Cubic(cubic.id, cubic.p1, cubic.c1,
                                       cubic.c2, cubic.p2,
                                       construction=cubic.construction)
        if cubic.selected:
            model.selection.add(cubic.id)
    for c in data.constraints:
        value = math.degrees(c.value_angle) if c.type == ANGLE else c.value
        model.constraints[c.id] = Constraint(
            c.id, c.type, c.a, c.b, value, offset=c.offset, param=c.param, c=c.c)
    model.next_id = max(data.next_id, 1)
    return model


def save_model(model: SketchModel, obj) -> None:
    with suspended_updates():
        data = obj.sketch_cad
        data.points.clear()
        data.lines.clear()
        data.circles.clear()
        data.arcs.clear()
        data.cubics.clear()
        data.constraints.clear()
        for p in model.points.values():
            item = data.points.add()
            item.id = p.id
            item.co = (p.u, p.v)
            item.selected = p.id in model.selection
        for line in model.lines.values():
            item = data.lines.add()
            item.id = line.id
            item.a = line.a
            item.b = line.b
            item.selected = line.id in model.selection
            item.construction = line.construction
        for circle in model.circles.values():
            item = data.circles.add()
            item.id = circle.id
            item.center = circle.center
            item.radius = circle.radius
            item.selected = circle.id in model.selection
            item.construction = circle.construction
        for arc in model.arcs.values():
            item = data.arcs.add()
            item.id = arc.id
            item.center = arc.center
            item.start = arc.start
            item.end = arc.end
            item.selected = arc.id in model.selection
            item.construction = arc.construction
        for cubic in model.cubics.values():
            item = data.cubics.add()
            item.id = cubic.id
            item.p1 = cubic.p1
            item.c1 = cubic.c1
            item.c2 = cubic.c2
            item.p2 = cubic.p2
            item.selected = cubic.id in model.selection
            item.construction = cubic.construction
        for c in model.constraints.values():
            item = data.constraints.add()
            item.id = c.id
            item.type = c.type
            item.a = c.a
            item.b = c.b
            if c.type in (DISTANCE, RADIUS):
                item.value = c.value
            elif c.type == ANGLE:
                item.value_angle = math.radians(c.value)
            item.offset = c.offset
            item.param = c.param
            item.c = c.c
        data.next_id = model.next_id


_classes = (
    SketchPointProp,
    SketchLineProp,
    SketchCircleProp,
    SketchArcProp,
    SketchCubicProp,
    SketchConstraintProp,
    SketchProfileProp,
    SketchCadObjectData,
    SketchParamProp,
)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    bpy.types.Object.sketch_cad = bpy.props.PointerProperty(type=SketchCadObjectData)
    bpy.types.Scene.sketch_cad_params = bpy.props.CollectionProperty(
        type=SketchParamProp)


def unregister():
    del bpy.types.Scene.sketch_cad_params
    del bpy.types.Object.sketch_cad
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)

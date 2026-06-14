"""Dividi (split/break): spezza un'entità nel punto cliccato.

È un taglio senza rimozione: la linea o l'arco bersaglio diventa due
entità reali che condividono il nuovo punto. Risolve il caso "voglio il
punto medio di metà segmento": prima si divide A in A′/A″, poi i loro
punti medi esistono come entità a sé. I vincoli sull'entità divisa
vengono rimossi (come nel trim); il flag di costruzione è ereditato.
Cerchi e curve di Bézier non sono divisibili (servono 2 punti / de
Casteljau): l'operatore lo segnala.
"""

import math

from .model import SketchModel

_EPS_T = 1e-6
_MERGE_EPS = 1e-6


def split_at(model: SketchModel, eid: int, u: float, v: float) -> bool:
    """Divide l'entità eid nel punto più vicino a (u, v). Ritorna True se
    la divisione è avvenuta."""
    if eid in model.lines:
        return _split_line(model, eid, (u, v))
    if eid in model.arcs:
        return _split_arc(model, eid, (u, v))
    return False


def _pt(model, pid):
    p = model.points[pid]
    return (p.u, p.v)


def _split_line(model, eid, click):
    line = model.lines[eid]
    a, b = _pt(model, line.a), _pt(model, line.b)
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 < 1e-18:
        return False
    t = ((click[0] - a[0]) * dx + (click[1] - a[1]) * dy) / length2
    if t <= _EPS_T or t >= 1.0 - _EPS_T:
        return False  # click su un estremo: niente da dividere
    split = model.add_point(a[0] + dx * t, a[1] + dy * t, merge_eps=_MERGE_EPS)
    if split in (line.a, line.b):
        return False
    model.add_line(line.a, split, construction=line.construction)
    model.add_line(split, line.b, construction=line.construction)
    model.delete_entities({eid})
    return True


def _split_arc(model, eid, click):
    arc = model.arcs[eid]
    center = _pt(model, arc.center)
    start = _pt(model, arc.start)
    radius = math.hypot(start[0] - center[0], start[1] - center[1])
    if radius < 1e-9:
        return False
    theta0 = math.atan2(start[1] - center[1], start[0] - center[0])
    end = _pt(model, arc.end)
    sweep = (math.atan2(end[1] - center[1], end[0] - center[0]) - theta0) % (2 * math.pi)
    rel = (math.atan2(click[1] - center[1], click[0] - center[0]) - theta0) % (2 * math.pi)
    if rel <= _EPS_T or rel >= sweep - _EPS_T:
        return False  # click su un estremo dell'arco
    ang = theta0 + rel
    split = model.add_point(center[0] + radius * math.cos(ang),
                            center[1] + radius * math.sin(ang),
                            merge_eps=_MERGE_EPS)
    if split in (arc.center, arc.start, arc.end):
        return False
    model.add_arc(arc.center, arc.start, split, construction=arc.construction)
    model.add_arc(arc.center, split, arc.end, construction=arc.construction)
    model.delete_entities({eid})
    return True

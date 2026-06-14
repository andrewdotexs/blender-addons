"""Raccordo (fillet) e smusso (chamfer) di un angolo tra due linee.

Dato un vertice condiviso da esattamente due linee, l'angolo vivo viene
sostituito da un arco tangente a entrambe (fillet) o da un segmento che
taglia lo spigolo (chamfer). I lati vengono accorciati ai punti di
tangenza; il vertice originale, rimasto orfano, sparisce. I vincoli
delle due linee modificate vengono rimossi (come nel trim/split).
"""

import math

from .model import SketchModel

_EPS = 1e-9


def _corner_lines(model, point_id):
    """Le due linee che condividono il vertice, o None se non sono due."""
    lines = [line for line in model.lines.values()
             if point_id in (line.a, line.b)]
    if len(lines) != 2:
        return None
    return lines


def _corner_geometry(model, point_id, l1, l2):
    """Dati geometrici dell'angolo, o None se degenere/collineare."""
    v = model.points[point_id]
    a_id = l1.b if l1.a == point_id else l1.a
    b_id = l2.b if l2.a == point_id else l2.a
    if a_id == b_id:
        return None
    pa, pb = model.points[a_id], model.points[b_id]
    d1 = (pa.u - v.u, pa.v - v.v)
    d2 = (pb.u - v.u, pb.v - v.v)
    len1 = math.hypot(*d1)
    len2 = math.hypot(*d2)
    if len1 < _EPS or len2 < _EPS:
        return None
    u1 = (d1[0] / len1, d1[1] / len1)
    u2 = (d2[0] / len2, d2[1] / len2)
    cosphi = max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))
    phi = math.acos(cosphi)              # angolo vivo del corner
    if phi < 1e-6 or phi > math.pi - 1e-6:
        return None                      # linee collineari: niente angolo
    return {
        'v': (v.u, v.v), 'a_id': a_id, 'b_id': b_id,
        'u1': u1, 'u2': u2, 'len1': len1, 'len2': len2,
        'phi': phi, 'half': phi / 2.0,
    }


def _tangent_points(g, dist):
    """Punti di tangenza a distanza dist dal vertice lungo i due lati."""
    v, u1, u2 = g['v'], g['u1'], g['u2']
    t1 = (v[0] + u1[0] * dist, v[1] + u1[1] * dist)
    t2 = (v[0] + u2[0] * dist, v[1] + u2[1] * dist)
    return t1, t2


def chamfer_corner(model: SketchModel, point_id: int, distance: float) -> bool:
    """Sostituisce l'angolo con un segmento a `distance` dal vertice."""
    lines = _corner_lines(model, point_id)
    if lines is None or distance <= _EPS:
        return False
    l1, l2 = lines
    g = _corner_geometry(model, point_id, l1, l2)
    if g is None or distance >= g['len1'] - _EPS or distance >= g['len2'] - _EPS:
        return False
    t1, t2 = _tangent_points(g, distance)
    constr = l1.construction or l2.construction
    pt1 = model.add_point(*t1)
    pt2 = model.add_point(*t2)
    model.add_line(g['a_id'], pt1, construction=l1.construction)
    model.add_line(g['b_id'], pt2, construction=l2.construction)
    model.add_line(pt1, pt2, construction=constr)
    model.delete_entities({l1.id, l2.id})  # il vertice orfano sparisce
    return True


def fillet_corner(model: SketchModel, point_id: int, radius: float) -> bool:
    """Sostituisce l'angolo con un arco di raggio `radius` tangente ai lati."""
    lines = _corner_lines(model, point_id)
    if lines is None or radius <= _EPS:
        return False
    l1, l2 = lines
    g = _corner_geometry(model, point_id, l1, l2)
    if g is None:
        return False
    # distanza dei punti di tangenza dal vertice e raggio del centro
    dist = radius / math.tan(g['half'])
    if dist >= g['len1'] - _EPS or dist >= g['len2'] - _EPS:
        return False                     # raggio troppo grande per i lati
    t1, t2 = _tangent_points(g, dist)
    v, u1, u2 = g['v'], g['u1'], g['u2']
    bis = (u1[0] + u2[0], u1[1] + u2[1])
    bis_len = math.hypot(*bis)
    if bis_len < _EPS:
        return False
    center_dist = radius / math.sin(g['half'])
    center = (v[0] + bis[0] / bis_len * center_dist,
              v[1] + bis[1] / bis_len * center_dist)

    pt1 = model.add_point(*t1)
    pt2 = model.add_point(*t2)
    pc = model.add_point(*center)
    model.add_line(g['a_id'], pt1, construction=l1.construction)
    model.add_line(g['b_id'], pt2, construction=l2.construction)
    # l'arco minore (sweep < π): scegli start/end che danno il verso corto
    a1 = math.atan2(t1[1] - center[1], t1[0] - center[0])
    a2 = math.atan2(t2[1] - center[1], t2[0] - center[0])
    sweep_12 = (a2 - a1) % (2 * math.pi)
    constr = l1.construction or l2.construction
    if sweep_12 <= math.pi:
        model.add_arc(pc, pt1, pt2, construction=constr)
    else:
        model.add_arc(pc, pt2, pt1, construction=constr)
    model.delete_entities({l1.id, l2.id})
    return True

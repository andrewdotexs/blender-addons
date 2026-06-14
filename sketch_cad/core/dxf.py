"""Esportazione DXF del profilo 2D dello sketch (per officina/laser).

Scrive un DXF ASCII minimale (sezione ENTITIES) con LINE, CIRCLE, ARC e
le curve approssimate come segmenti. Le coordinate sono quelle locali 2D
dello sketch (u, v). La geometria di costruzione finisce su un layer
dedicato "CONSTRUCTION" così i software CAM possono ignorarla.
"""

import math

from . import geom
from .model import SketchModel


def _pair(code, value):
    return f"{code}\n{value}\n"


def _line(a, b, layer):
    return (_pair(0, "LINE") + _pair(8, layer)
            + _pair(10, f"{a[0]:.6f}") + _pair(20, f"{a[1]:.6f}") + _pair(30, "0.0")
            + _pair(11, f"{b[0]:.6f}") + _pair(21, f"{b[1]:.6f}") + _pair(31, "0.0"))


def _circle(center, radius, layer):
    return (_pair(0, "CIRCLE") + _pair(8, layer)
            + _pair(10, f"{center[0]:.6f}") + _pair(20, f"{center[1]:.6f}")
            + _pair(30, "0.0") + _pair(40, f"{radius:.6f}"))


def _arc(center, radius, start_deg, end_deg, layer):
    return (_pair(0, "ARC") + _pair(8, layer)
            + _pair(10, f"{center[0]:.6f}") + _pair(20, f"{center[1]:.6f}")
            + _pair(30, "0.0") + _pair(40, f"{radius:.6f}")
            + _pair(50, f"{start_deg:.6f}") + _pair(51, f"{end_deg:.6f}"))


def _layer(entity):
    return "CONSTRUCTION" if entity.construction else "0"


def to_dxf(model: SketchModel) -> str:
    """Ritorna il contenuto DXF dello sketch."""
    body = _pair(0, "SECTION") + _pair(2, "ENTITIES")

    for line in model.lines.values():
        a = model.points[line.a]
        b = model.points[line.b]
        body += _line((a.u, a.v), (b.u, b.v), _layer(line))

    for circle in model.circles.values():
        center = model.points[circle.center]
        body += _circle((center.u, center.v), circle.radius, _layer(circle))

    for arc in model.arcs.values():
        center = model.points[arc.center]
        start = model.points[arc.start]
        end = model.points[arc.end]
        radius = math.hypot(start.u - center.u, start.v - center.v)
        start_deg = math.degrees(math.atan2(start.v - center.v, start.u - center.u))
        end_deg = math.degrees(math.atan2(end.v - center.v, end.u - center.u))
        body += _arc((center.u, center.v), radius, start_deg, end_deg, _layer(arc))

    # le curve di Bézier non hanno un equivalente semplice: segmenti
    for cubic in model.cubics.values():
        pts = geom.cubic_points(
            *((model.points[q].u, model.points[q].v)
              for q in (cubic.p1, cubic.c1, cubic.c2, cubic.p2)))
        layer = _layer(cubic)
        for s, e in zip(pts, pts[1:]):
            body += _line(s, e, layer)

    body += _pair(0, "ENDSEC") + _pair(0, "EOF")
    return body

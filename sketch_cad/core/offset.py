"""Offset di profilo: copia parallela di un loop chiuso di linee a distanza d.

distance > 0 allarga (verso l'esterno), < 0 restringe (verso l'interno),
rispetto all'orientamento del loop. Ogni lato viene traslato lungo la sua
normale e i nuovi vertici sono l'intersezione dei lati adiacenti traslati.
Limite: solo loop di linee (no archi/curve); le concavità strette che
auto-intersecano non vengono ripulite.
"""

import math

from . import geom
from .model import SketchModel

_EPS = 1e-9


def offset_polygon(coords, distance):
    """Offset di un poligono CCW (lista di (x,y)) → nuova lista di vertici.

    None se un lato è degenere o due lati adiacenti traslati sono paralleli
    (offset non definito in quel vertice).
    """
    n = len(coords)
    if n < 3:
        return None
    # normale esterna di ogni lato (per CCW: (dy,-dx) normalizzata)
    shifted = []  # (punto_su_lato_traslato, direzione_lato)
    for i in range(n):
        a = coords[i]
        b = coords[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        if length < _EPS:
            return None
        nx, ny = dy / length, -dx / length
        pa = (a[0] + nx * distance, a[1] + ny * distance)
        shifted.append((pa, (dx, dy)))

    out = []
    for i in range(n):
        # vertice i = intersezione del lato traslato (i-1) e (i)
        p0, d0 = shifted[(i - 1) % n]
        p1, d1 = shifted[i]
        det = d0[0] * d1[1] - d0[1] * d1[0]
        if abs(det) < _EPS:
            return None  # lati adiacenti collineari: vertice non definito
        t = ((p1[0] - p0[0]) * d1[1] - (p1[1] - p0[1]) * d1[0]) / det
        out.append((p0[0] + d0[0] * t, p0[1] + d0[1] * t))
    return out


def _ordered_loop(model, line_ids):
    """Ordina gli id linea in un ciclo chiuso di punti, o None se non lo è."""
    adjacency = {}
    for lid in line_ids:
        line = model.lines.get(lid)
        if line is None:
            return None
        adjacency.setdefault(line.a, []).append(line.b)
        adjacency.setdefault(line.b, []).append(line.a)
    if not adjacency or any(len(v) != 2 for v in adjacency.values()):
        return None  # non è un ciclo semplice
    start = min(adjacency)
    order = [start]
    prev, cur = start, adjacency[start][0]
    while cur != start:
        order.append(cur)
        nxt = [p for p in adjacency[cur] if p != prev]
        if not nxt:
            return None
        prev, cur = cur, nxt[0]
    if len(order) != len(adjacency):
        return None  # più componenti / non tutti i punti raggiunti
    return order


def offset_lines(model: SketchModel, line_ids: set[int], distance: float) -> int:
    """Crea l'offset di un loop chiuso di linee; ritorna i lati creati (0 = no)."""
    order = _ordered_loop(model, line_ids)
    if order is None:
        return 0
    coords = [(model.points[p].u, model.points[p].v) for p in order]
    if geom.polygon_area(coords) < 0:       # normalizza a CCW
        coords.reverse()
    new_coords = offset_polygon(coords, distance)
    if new_coords is None:
        return 0
    construction = all(model.lines[i].construction for i in line_ids)
    pids = [model.add_point(u, v) for u, v in new_coords]
    created = 0
    for i in range(len(pids)):
        if model.add_line(pids[i], pids[(i + 1) % len(pids)],
                          construction=construction) is not None:
            created += 1
    return created

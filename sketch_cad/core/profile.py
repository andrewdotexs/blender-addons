"""Riconoscimento dei profili chiusi (facce) nel grafo dello sketch.

Il grafo è un multigrafo planare: gli edge sono linee, archi e curve
(tra i due estremi; centro dell'arco e maniglie della curva non fanno
parte del bordo). Dopo aver potato le code (segmenti appesi), si
enumerano le FACCE MINIME del grafo planare con la traversata degli
half-edge "gira a destra": questo riconosce anche regioni che
condividono un lato (due triangoli con la diagonale in comune) o un
vertice. I cerchi sono profili a sé e non passano da qui.

Limiti: i fori (loop annidati di componenti separate) non sono trattati
come tali — restano due facce piene; per i fori si usano le booleane.
"""

import math
from dataclasses import dataclass

from . import geom
from .model import SketchModel

LINE = 'LINE'
ARC = 'ARC'
CUBIC = 'CUBIC'

_EPS_AREA = 1e-9


@dataclass
class Loop:
    points: list[int]             # vertici del bordo in ordine
    edges: list[tuple[str, int]]  # edges[i] collega points[i] → points[(i+1) % n]


def loop_signature(loop: Loop) -> str:
    """Firma canonica del profilo = insieme ordinato dei suoi lati.

    Stabile finché il contorno usa gli stessi lati: serve a legare un
    valore (es. l'altezza di estrusione) a un profilo che viene
    ricalcolato a ogni modifica.
    """
    return "|".join(sorted(f"{kind}{eid}" for kind, eid in loop.edges))


def signed_area(model: SketchModel, point_ids: list[int]) -> float:
    """Area con segno del poligono dei vertici (shoelace, archi come corde)."""
    return geom.polygon_area([(model.points[p].u, model.points[p].v)
                              for p in point_ids])


def _departure_dir(model, kind, eid, tail):
    """Direzione (tangente) con cui un edge lascia il vertice tail."""
    if kind == LINE:
        line = model.lines[eid]
        other = line.b if tail == line.a else line.a
        p, q = model.points[tail], model.points[other]
        d = (q.u - p.u, q.v - p.v)
    elif kind == ARC:
        arc = model.arcs[eid]
        c = model.points[arc.center]
        v = model.points[tail]
        rx, ry = v.u - c.u, v.v - c.v
        # l'arco va CCW da start a end: tangente CCW = rot+90 del raggio
        d = (-ry, rx) if tail == arc.start else (ry, -rx)
    else:  # CUBIC
        cubic = model.cubics[eid]
        handle = cubic.c1 if tail == cubic.p1 else cubic.c2
        p, h = model.points[tail], model.points[handle]
        d = (h.u - p.u, h.v - p.v)
    if abs(d[0]) < 1e-12 and abs(d[1]) < 1e-12:
        # tangente degenere (maniglia sul punto): ripiega sulla corda
        return _chord_dir(model, kind, eid, tail)
    return d


def _chord_dir(model, kind, eid, tail):
    if kind == LINE:
        line = model.lines[eid]
        other = line.b if tail == line.a else line.a
    elif kind == ARC:
        arc = model.arcs[eid]
        other = arc.end if tail == arc.start else arc.start
    else:
        cubic = model.cubics[eid]
        other = cubic.p2 if tail == cubic.p1 else cubic.p1
    p, q = model.points[tail], model.points[other]
    return (q.u - p.u, q.v - p.v)


def find_closed_loops(model: SketchModel) -> list[Loop]:
    """Facce minime del grafo (linee+archi+curve non di costruzione).

    Ogni loop parte dal punto con id minimo; l'orientamento NON è
    normalizzato (lo fa tessellate_loop sulla geometria reale).
    """
    # multigrafo: nodo → [(altro_nodo, kind, edge_id)]
    adjacency: dict[int, list[tuple[int, str, int]]] = {}

    def add_edge(kind, eid, a, b):
        adjacency.setdefault(a, []).append((b, kind, eid))
        adjacency.setdefault(b, []).append((a, kind, eid))

    # la geometria di costruzione non partecipa ai profili
    for line in model.lines.values():
        if not line.construction:
            add_edge(LINE, line.id, line.a, line.b)
    for arc in model.arcs.values():
        if not arc.construction:
            add_edge(ARC, arc.id, arc.start, arc.end)
    for cubic in model.cubics.values():
        if not cubic.construction:
            add_edge(CUBIC, cubic.id, cubic.p1, cubic.p2)

    # potatura iterativa delle foglie (code, segmenti appesi): resta solo
    # la parte 2-connessa, dove ogni vertice ha grado ≥ 2
    leaves = [n for n, edges in adjacency.items() if len(edges) <= 1]
    while leaves:
        node = leaves.pop()
        edges = adjacency.pop(node, None)
        if edges is None:
            continue
        for other, _kind, eid in edges:
            remaining = adjacency.get(other)
            if remaining is None:
                continue
            remaining[:] = [e for e in remaining if e[2] != eid]
            if len(remaining) <= 1:
                leaves.append(other)

    if not adjacency:
        return []

    # half-edge: (tail, head, kind, eid); indice nel vettore = id half-edge.
    # twin di ogni edge: i due half-edge con lo stesso eid e tail/head scambiati.
    half_edges = []          # lista di dict
    outgoing: dict[int, list[int]] = {}  # vertice → indici half-edge uscenti
    twin: dict[int, int] = {}            # indice half-edge → indice gemello
    seen_edge: dict[int, int] = {}       # eid → indice del primo half-edge

    for tail, edges in adjacency.items():
        for other, kind, eid in edges:
            dx, dy = _departure_dir(model, kind, eid, tail)
            idx = len(half_edges)
            half_edges.append({'tail': tail, 'head': other,
                               'kind': kind, 'eid': eid,
                               'angle': math.atan2(dy, dx)})
            outgoing.setdefault(tail, []).append(idx)
            if eid in seen_edge:
                twin[idx] = seen_edge[eid]
                twin[seen_edge[eid]] = idx
            else:
                seen_edge[eid] = idx

    for v in outgoing:
        outgoing[v].sort(key=lambda i: half_edges[i]['angle'])

    def next_half_edge(h):
        """Prossimo half-edge della faccia: vicino orario del gemello."""
        head = half_edges[h]['head']
        t = twin[h]
        ring = outgoing[head]
        pos = ring.index(t)
        return ring[(pos - 1) % len(ring)]

    loops: list[Loop] = []
    used = set()
    for start in range(len(half_edges)):
        if start in used:
            continue
        seq = []
        h = start
        while h not in used:
            used.add(h)
            seq.append(h)
            h = next_half_edge(h)
            if h == start:
                break
        points = [half_edges[i]['tail'] for i in seq]
        edges_seq = [(half_edges[i]['kind'], half_edges[i]['eid']) for i in seq]
        if len(points) < 2:
            continue
        # area VERA del bordo (curve incluse) nell'ordine di traversata:
        # le facce interne risultano antiorarie (area > 0); la faccia
        # esterna gira in senso orario (area < 0) e viene scartata.
        area = geom.polygon_area(_loop_boundary(model, points, edges_seq))
        if area > _EPS_AREA:
            loops.append(_rotate_to_min(points, edges_seq))

    return loops


def _loop_boundary(model, points, edges):
    """Coordinate del bordo nell'ordine dato (archi e curve discretizzati)."""
    coords: list[tuple[float, float]] = []
    for i, pid in enumerate(points):
        p = model.points[pid]
        coords.append((p.u, p.v))
        kind, eid = edges[i]
        if kind == ARC:
            arc = model.arcs[eid]
            center = model.points[arc.center]
            start = model.points[arc.start]
            end = model.points[arc.end]
            pts = geom.arc_points((center.u, center.v), (start.u, start.v),
                                  (end.u, end.v))
            if pid == arc.end:  # arco percorso al contrario nel loop
                pts = pts[::-1]
            coords.extend(pts[1:-1])
        elif kind == CUBIC:
            cubic = model.cubics[eid]
            pts = geom.cubic_points(
                *((model.points[q].u, model.points[q].v)
                  for q in (cubic.p1, cubic.c1, cubic.c2, cubic.p2)))
            if pid == cubic.p2:  # curva percorsa al contrario nel loop
                pts = pts[::-1]
            coords.extend(pts[1:-1])
    return coords


def _rotate_to_min(points, edges):
    """Ruota il loop perché parta dal punto con id minimo (determinismo)."""
    k = points.index(min(points))
    return Loop(points[k:] + points[:k], edges[k:] + edges[:k])


def tessellate_loop(model: SketchModel, loop: Loop) -> list[tuple[float, float]]:
    """Coordinate del bordo del loop, archi e curve discretizzati, antiorario.

    L'orientamento viene normalizzato sulla geometria tessellata (area
    positiva → normale della faccia verso +Z), che resta corretto anche
    per loop di due punti dove il poligono dei vertici è degenere.
    """
    coords = _loop_boundary(model, loop.points, loop.edges)
    if coords and geom.polygon_area(coords) < 0:
        coords.reverse()
    return coords

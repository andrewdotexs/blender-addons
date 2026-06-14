"""Pattern: ripetizione di entità in serie lineare o circolare.

Duplica le entità selezionate applicando una trasformazione ai loro punti
(traslazione per il lineare, rotazione attorno a un centro per il
circolare). Traslazione e rotazione conservano il verso, quindi gli archi
non scambiano start/end (a differenza del mirror). Operazione puramente
geometrica.
"""

import math

from .model import SketchModel


def _copy_with(model, lines, circles, arcs, cubics, fn):
    """Crea una copia delle entità con i punti trasformati da fn; ritorna
    il numero di entità create."""
    cache: dict[int, int] = {}

    def mapped(pid):
        if pid not in cache:
            p = model.points[pid]
            cache[pid] = model.add_point(*fn((p.u, p.v)))
        return cache[pid]

    created = 0
    for line in lines:
        if model.add_line(mapped(line.a), mapped(line.b),
                          construction=line.construction) is not None:
            created += 1
    for circle in circles:
        model.add_circle(mapped(circle.center), circle.radius,
                         construction=circle.construction)
        created += 1
    for arc in arcs:
        model.add_arc(mapped(arc.center), mapped(arc.start), mapped(arc.end),
                      construction=arc.construction)
        created += 1
    for cubic in cubics:
        model.add_cubic(mapped(cubic.p1), mapped(cubic.c1),
                        mapped(cubic.c2), mapped(cubic.p2),
                        construction=cubic.construction)
        created += 1
    return created


def _collect(model, entity_ids):
    return (
        [model.lines[i] for i in entity_ids if i in model.lines],
        [model.circles[i] for i in entity_ids if i in model.circles],
        [model.arcs[i] for i in entity_ids if i in model.arcs],
        [model.cubics[i] for i in entity_ids if i in model.cubics],
    )


def linear_pattern(model: SketchModel, entity_ids: set[int],
                   step: tuple[float, float], count: int) -> int:
    """count istanze totali lungo step (count-1 copie). Ritorna entità create."""
    if count < 2:
        return 0
    lines, circles, arcs, cubics = _collect(model, entity_ids)
    if not (lines or circles or arcs or cubics):
        return 0
    created = 0
    for k in range(1, count):
        dx, dy = step[0] * k, step[1] * k
        created += _copy_with(model, lines, circles, arcs, cubics,
                              lambda p, dx=dx, dy=dy: (p[0] + dx, p[1] + dy))
    return created


def circular_pattern(model: SketchModel, entity_ids: set[int],
                     center: tuple[float, float], count: int,
                     total_angle_deg: float = 360.0) -> int:
    """count istanze attorno a center; passo = total_angle/count. count-1 copie."""
    if count < 2:
        return 0
    lines, circles, arcs, cubics = _collect(model, entity_ids)
    if not (lines or circles or arcs or cubics):
        return 0
    cx, cy = center
    step = math.radians(total_angle_deg) / count
    created = 0
    for k in range(1, count):
        ang = step * k
        cos_a, sin_a = math.cos(ang), math.sin(ang)

        def rot(p, cos_a=cos_a, sin_a=sin_a):
            x, y = p[0] - cx, p[1] - cy
            return (cx + x * cos_a - y * sin_a, cy + x * sin_a + y * cos_a)

        created += _copy_with(model, lines, circles, arcs, cubics, rot)
    return created

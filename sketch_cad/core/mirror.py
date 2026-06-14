"""Mirror: copia speculare di entità rispetto a un asse (una linea).

Crea geometria nuova riflettendo i punti delle entità selezionate e
duplicando linee, cerchi, archi e curve. La riflessione inverte il verso
degli archi (CCW→CW): il duplicato scambia start ed end per restare un
arco CCW valido. L'asse stesso non viene duplicato. Operazione puramente
geometrica (niente vincoli): per la simmetria parametrica c'è il vincolo
SYMMETRIC.
"""

from .model import SketchModel

_EPS = 1e-12


def reflect_point(p, p0, direction):
    """Riflette il punto p rispetto alla retta per p0 con direzione `direction`."""
    nx, ny = -direction[1], direction[0]          # normale
    nlen = (nx * nx + ny * ny) ** 0.5
    if nlen < _EPS:
        return p
    nx, ny = nx / nlen, ny / nlen
    d = (p[0] - p0[0]) * nx + (p[1] - p0[1]) * ny  # distanza con segno
    return (p[0] - 2.0 * d * nx, p[1] - 2.0 * d * ny)


def mirror_entities(model: SketchModel, axis_line_id: int,
                    entity_ids: set[int]) -> int:
    """Specchia le entità selezionate rispetto all'asse; ritorna quante create.

    `entity_ids` può contenere qualsiasi selezione: vengono specchiate solo
    linee, cerchi, archi e curve (l'asse escluso).
    """
    if axis_line_id not in model.lines:
        return 0
    axis = model.lines[axis_line_id]
    pa, pb = model.points[axis.a], model.points[axis.b]
    p0 = (pa.u, pa.v)
    direction = (pb.u - pa.u, pb.v - pa.v)

    lines = [model.lines[i] for i in entity_ids
             if i in model.lines and i != axis_line_id]
    circles = [model.circles[i] for i in entity_ids if i in model.circles]
    arcs = [model.arcs[i] for i in entity_ids if i in model.arcs]
    cubics = [model.cubics[i] for i in entity_ids if i in model.cubics]
    if not (lines or circles or arcs or cubics):
        return 0

    # riflette una volta sola ogni punto coinvolto (i punti condivisi
    # restano condivisi anche nel duplicato)
    mirror_pt: dict[int, int] = {}

    def mapped(pid):
        if pid not in mirror_pt:
            p = model.points[pid]
            ru, rv = reflect_point((p.u, p.v), p0, direction)
            mirror_pt[pid] = model.add_point(ru, rv)
        return mirror_pt[pid]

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
        # la riflessione inverte il verso: scambia start ed end
        model.add_arc(mapped(arc.center), mapped(arc.end), mapped(arc.start),
                      construction=arc.construction)
        created += 1
    for cubic in cubics:
        model.add_cubic(mapped(cubic.p1), mapped(cubic.c1),
                        mapped(cubic.c2), mapped(cubic.p2),
                        construction=cubic.construction)
        created += 1
    return created

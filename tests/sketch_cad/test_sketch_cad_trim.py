import math

from core import constraints as C
from core.model import SketchModel
from core.trim import trim_at


def _cross(m):
    """Croce: orizzontale (-1,0)-(1,0) e verticale (0,-1)-(0,1), nessun punto condiviso."""
    a = m.add_point(-1.0, 0.0)
    b = m.add_point(1.0, 0.0)
    c = m.add_point(0.0, -1.0)
    d = m.add_point(0.0, 1.0)
    h = m.add_line(a, b)
    v = m.add_line(c, d)
    return (a, b, c, d), (h, v)


def test_trim_braccio_destro_della_croce():
    m = SketchModel()
    (a, b, c, d), (h, v) = _cross(m)
    assert trim_at(m, h, 0.5, 0.0)
    assert v in m.lines  # la verticale resta intera
    assert h not in m.lines
    assert len(m.lines) == 2
    survivors = [line for line in m.lines.values() if line.id != v]
    assert len(survivors) == 1
    pts = {tuple((round(m.points[p].u, 9), round(m.points[p].v, 9)))
           for p in (survivors[0].a, survivors[0].b)}
    assert pts == {(-1.0, 0.0), (0.0, 0.0)}  # resta il braccio sinistro
    # b (1, 0) era orfano dopo il trim: sparito
    assert b not in m.points


def test_trim_centro_spezza_in_due():
    # tre linee: due verticali tagliano l'orizzontale in due punti interni
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(3.0, 0.0)
    h = m.add_line(a, b)
    m.add_line(m.add_point(1.0, -1.0), m.add_point(1.0, 1.0))
    m.add_line(m.add_point(2.0, -1.0), m.add_point(2.0, 1.0))
    assert trim_at(m, h, 1.5, 0.0)  # click tra i due tagli
    # restano i pezzi [0,1] e [2,3] più le due verticali
    assert len(m.lines) == 4
    assert a in m.points and b in m.points


def test_trim_linea_senza_intersezioni_cancella():
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(1.0, 0.0)
    line = m.add_line(a, b)
    m.add_constraint(C.HORIZONTAL, line)
    assert trim_at(m, line, 0.5, 0.0)
    assert not m.lines and not m.points and not m.constraints


def test_trim_cerchio_con_secante_diventa_arco():
    # cerchio r=1 al centro; corda esatta da (-1,0) a (1,0):
    # trim della metà superiore → resta l'arco inferiore, agganciato
    # (merge) agli endpoint della corda → mezzaluna chiusa
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    a = m.add_point(-1.0, 0.0)
    b = m.add_point(1.0, 0.0)
    m.add_line(a, b)
    circle = m.add_circle(ctr, 1.0)
    assert trim_at(m, circle, 0.0, 1.0)  # click in alto
    assert not m.circles
    assert len(m.arcs) == 1
    arc = next(iter(m.arcs.values()))
    # merge: l'arco riusa gli endpoint della corda
    assert {arc.start, arc.end} == {a, b}
    # arco CCW da (-1,0) a (1,0) = semicerchio inferiore: il punto basso vi appartiene
    from core.geom import arc_sweep
    sweep = arc_sweep((0.0, 0.0), (m.points[arc.start].u, m.points[arc.start].v),
                      (m.points[arc.end].u, m.points[arc.end].v))
    assert abs(sweep - math.pi) < 1e-6


def test_trim_cerchio_senza_intersezioni_cancella():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    circle = m.add_circle(ctr, 1.0)
    m.add_constraint(C.RADIUS, circle, value=1.0)
    assert trim_at(m, circle, 0.0, 1.0)
    assert not m.circles and not m.points and not m.constraints


def test_trim_arco_nel_mezzo_produce_due_archi():
    # semicerchio superiore da (1,0) a (-1,0), tagliato dalla verticale x=0
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(1.0, 0.0)
    e = m.add_point(-1.0, 0.0)
    arc = m.add_arc(ctr, s, e)
    m.add_line(m.add_point(0.0, 0.5), m.add_point(0.0, 1.5))
    # click vicino alla cima ma dentro il primo quarto (t fra 0 e il taglio a 90°)
    assert trim_at(m, arc, math.cos(math.radians(45)), math.sin(math.radians(45)))
    assert arc not in m.arcs
    assert len(m.arcs) == 1  # resta il quarto da (0,1) a (-1,0)
    rest = next(iter(m.arcs.values()))
    start_pt = (m.points[rest.start].u, m.points[rest.start].v)
    assert abs(start_pt[0]) < 1e-6 and abs(start_pt[1] - 1.0) < 1e-6
    assert rest.end == e


def test_trim_t_junction_riusa_il_punto_esistente():
    # linea A(0,0)-B(2,0); linea che parte ESATTAMENTE da (1,0) verso l'alto:
    # il punto di taglio coincide e va riusato (merge), non duplicato
    m = SketchModel()
    a = m.add_point(0.0, 0.0)
    b = m.add_point(2.0, 0.0)
    h = m.add_line(a, b)
    t_pt = m.add_point(1.0, 0.0)
    top = m.add_point(1.0, 1.0)
    m.add_line(t_pt, top)
    assert trim_at(m, h, 1.5, 0.0)  # rimuovo il tratto destro
    survivors = [line for line in m.lines.values()
                 if {line.a, line.b} != {t_pt, top}]
    assert len(survivors) == 1
    # il segmento sinistro termina sul punto della T (stesso id, merge riuscito)
    assert {survivors[0].a, survivors[0].b} == {a, t_pt}
    assert len(m.points) == 3  # a, t_pt, top — b orfano sparito

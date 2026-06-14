import math

from core.dxf import to_dxf
from core.model import SketchModel


def _codes(dxf, code):
    """Tutti i valori per un dato group code (righe alternate code/valore)."""
    lines = dxf.split("\n")
    out = []
    for i in range(0, len(lines) - 1):
        if lines[i].strip() == str(code):
            out.append(lines[i + 1])
    return out


def test_dxf_struttura_minima():
    m = SketchModel()
    m.add_line(m.add_point(0.0, 0.0), m.add_point(1.0, 0.0))
    dxf = to_dxf(m)
    assert "SECTION" in dxf and "ENTITIES" in dxf
    assert "ENDSEC" in dxf and dxf.rstrip().endswith("EOF")


def test_dxf_linea():
    m = SketchModel()
    m.add_line(m.add_point(1.0, 2.0), m.add_point(3.0, 4.0))
    dxf = to_dxf(m)
    assert "LINE" in _codes(dxf, 0)
    assert "1.000000" in _codes(dxf, 10)  # x start
    assert "3.000000" in _codes(dxf, 11)  # x end


def test_dxf_cerchio():
    m = SketchModel()
    m.add_circle(m.add_point(2.0, 0.0), 1.5)
    dxf = to_dxf(m)
    assert "CIRCLE" in _codes(dxf, 0)
    assert "1.500000" in _codes(dxf, 40)  # raggio


def test_dxf_arco_angoli():
    m = SketchModel()
    ctr = m.add_point(0.0, 0.0)
    s = m.add_point(1.0, 0.0)   # angolo 0°
    e = m.add_point(0.0, 1.0)   # angolo 90°
    m.add_arc(ctr, s, e)
    dxf = to_dxf(m)
    assert "ARC" in _codes(dxf, 0)
    starts = [float(x) for x in _codes(dxf, 50)]
    ends = [float(x) for x in _codes(dxf, 51)]
    assert any(abs(v - 0.0) < 1e-4 for v in starts)
    assert any(abs(v - 90.0) < 1e-4 for v in ends)


def test_dxf_costruzione_su_layer_dedicato():
    m = SketchModel()
    m.add_line(m.add_point(0.0, 0.0), m.add_point(1.0, 0.0))
    m.add_line(m.add_point(0.0, 1.0), m.add_point(1.0, 1.0), construction=True)
    layers = _codes(to_dxf(m), 8)
    assert "0" in layers and "CONSTRUCTION" in layers


def test_dxf_curva_come_segmenti():
    m = SketchModel()
    p = [m.add_point(0.0, 0.0), m.add_point(1.0, 2.0),
         m.add_point(3.0, 2.0), m.add_point(4.0, 0.0)]
    m.add_cubic(*p)
    dxf = to_dxf(m)
    # la curva è esportata come molti segmenti LINE
    assert _codes(dxf, 0).count("LINE") > 5

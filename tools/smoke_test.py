"""Smoke test headless per le extensions del monorepo.

Crea una repo extensions temporanea puntata alla root del monorepo
(con --factory-startup non viene salvato nulla nelle preferenze), abilita
ogni extension trovata, esegue i test funzionali specifici, poi disabilita.

Per sketch_cad il test copre il criterio di accettazione dello Slice 1:
crea uno sketch, disegna una polilinea via API, salva il .blend, lo riapre
e verifica che i dati siano ancora lì.

Uso:
    blender --background --factory-startup --python-exit-code 1 --python tools/smoke_test.py
"""

import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
REPO_MODULE = "smoke_test"


def test_sketch_cad_persistenza(module_name):
    """Round-trip completo: new sketch → entità → save → open → verifica."""
    pkg = sys.modules[module_name]

    bpy.ops.sketch_cad.new_sketch()
    obj = bpy.context.view_layer.objects.active
    assert obj is not None and obj.sketch_cad.is_sketch, "new_sketch non ha attivato uno sketch"
    obj_name = obj.name

    model = pkg.props.load_model(obj)
    a = model.add_point(0.0, 0.0)
    b = model.add_point(2.0, 0.0)
    c = model.add_point(2.0, 1.0)
    closing = model.add_point(1e-9, 1e-9, merge_eps=1e-6)
    assert closing == a, "merge_eps non ha riusato il punto iniziale"
    assert model.add_line(a, b) is not None
    assert model.add_line(b, c) is not None
    assert model.add_line(c, a) is not None
    pkg.props.save_model(model, obj)

    blend_path = Path(tempfile.gettempdir()) / "sketch_cad_smoke.blend"
    blend_path.unlink(missing_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))

    obj = bpy.data.objects.get(obj_name)
    assert obj is not None, f"oggetto {obj_name} sparito dopo il reload"
    data = obj.sketch_cad
    assert data.is_sketch, "flag is_sketch perso dopo il reload"
    assert len(data.points) == 3, f"attesi 3 punti, trovati {len(data.points)}"
    assert len(data.lines) == 3, f"attese 3 linee, trovate {len(data.lines)}"

    model2 = sys.modules[module_name].props.load_model(obj)
    assert set(model2.points) == {model.points[p].id for p in model.points}
    assert model2.next_id == model.next_id, "next_id non persistito"
    print("OK: sketch_cad persistenza round-trip")

    # Slice 2: il triangolo chiuso diventa mesh-profilo + estrusione GN
    bpy.context.view_layer.objects.active = obj
    n_profiles = pkg.convert.rebuild_profile_mesh(obj)
    assert n_profiles == 1, f"atteso 1 profilo chiuso, trovati {n_profiles}"
    assert len(obj.data.polygons) == 1, "mesh-profilo non rigenerata"

    bpy.ops.sketch_cad.extrude()
    solid_obj = bpy.context.view_layer.objects.active
    assert solid_obj != obj, "l'estrusione deve creare un oggetto separato"
    assert pkg.convert.linked_source(solid_obj) == obj, "mesh estrusa non collegata"
    assert obj.hide_get(), "lo sketch deve nascondersi dopo l'estrusione"
    assert len(obj.modifiers) == 0, "lo sketch deve restare un puro disegno 2D"
    mod = pkg.convert.solid_modifier(solid_obj)
    assert mod is not None and mod.node_group is not None, "modificatore solido mancante"

    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_mesh = solid_obj.evaluated_get(depsgraph).data
    # triangolo estruso = base + 3 lati + top
    assert len(eval_mesh.polygons) == 5, f"attese 5 facce estruse, trovate {len(eval_mesh.polygons)}"
    zmax = max(v.co.z for v in eval_mesh.vertices)
    assert abs(zmax - 0.2) < 1e-6, f"altezza di default non applicata: zmax={zmax}"

    # parametrico: cambio l'altezza del profilo → il solido si aggiorna
    assert len(obj.sketch_cad.profiles) == 1, "profilo non sincronizzato"
    obj.sketch_cad.profiles[0].height = 0.7
    pkg.convert.rebuild_profile_mesh(obj)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_mesh = solid_obj.evaluated_get(depsgraph).data
    zmax = max(v.co.z for v in eval_mesh.vertices)
    assert abs(zmax - 0.7) < 1e-6, f"altezza per-profilo non applicata: zmax={zmax}"
    print("OK: sketch_cad estrusione per-profilo parametrica")

    # Slice 3: solver py-slvs dalla wheel bundled + vincoli persistenti
    assert pkg.core.solver.available(), \
        "py-slvs non importabile: wheel bundled non caricata dall'extension"
    consts = pkg.core.constraints
    model3 = pkg.props.load_model(obj)
    base = next(line for line in model3.lines.values()
                if model3.points[line.a].v == 0.0 and model3.points[line.b].v == 0.0)
    model3.add_constraint(consts.HORIZONTAL, base.id)
    model3.add_constraint(consts.DISTANCE, base.id, value=3.0)
    pkg.props.save_model(model3, obj)

    result = pkg.convert.resolve_and_update(obj)
    assert result.ok, f"solve fallito: {result.message} (falliti: {result.failed})"
    model4 = pkg.props.load_model(obj)
    pa, pb = model4.points[base.a], model4.points[base.b]
    import math
    base_len = math.hypot(pb.u - pa.u, pb.v - pa.v)
    assert abs(base_len - 3.0) < 1e-6, f"distanza non applicata: {base_len}"
    assert abs(pa.v - pb.v) < 1e-9, "orizzontalità non mantenuta"
    assert len(obj.data.polygons) == 1, "mesh-profilo non rigenerata dopo il solve"

    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    obj = bpy.data.objects[obj_name]
    assert len(obj.sketch_cad.constraints) == 2, "vincoli non persistiti nel .blend"
    print("OK: sketch_cad solver py-slvs + vincoli persistenti")

    # Slice 4: selezione e cancellazione a cascata
    model5 = pkg.props.load_model(obj)
    h_const = next(c for c in model5.constraints.values()
                   if c.type == consts.HORIZONTAL)
    base_id = h_const.a  # la base del triangolo, vincolata H + DISTANCE
    model5.selection = {base_id}
    removed = model5.delete_entities(model5.selection)
    assert removed == (0, 1, 2), \
        f"cascade errato: {removed} (attesi 0 punti, 1 linea, 2 vincoli)"
    pkg.props.save_model(model5, obj)
    pkg.convert.rebuild_profile_mesh(obj)
    assert len(obj.data.polygons) == 0, "profilo aperto: la mesh doveva svuotarsi"
    assert len(obj.sketch_cad.lines) == 2
    assert len(obj.sketch_cad.constraints) == 0

    # cancellare il punto condiviso delle due linee superstiti svuota lo sketch
    model6 = pkg.props.load_model(obj)
    shared = next(
        pid for pid in model6.points
        if sum(pid in (l.a, l.b) for l in model6.lines.values()) == 2)
    removed = model6.delete_entities({shared})
    assert removed == (3, 2, 0), f"cascade dal punto errato: {removed}"
    assert not model6.points and not model6.lines
    print("OK: sketch_cad selezione e cancellazione a cascata")

    # Slice 5: vincoli tra due linee (perpendicolare + lunghezze uguali)
    bpy.ops.sketch_cad.new_sketch()
    obj2 = bpy.context.view_layer.objects.active
    model7 = pkg.props.load_model(obj2)
    a = model7.add_point(0.0, 0.0)
    b = model7.add_point(3.0, 0.5)
    c = model7.add_point(0.0, 2.0)
    d = model7.add_point(2.0, 3.5)
    lab = model7.add_line(a, b)
    lcd = model7.add_line(c, d)
    model7.add_constraint(consts.PERPENDICULAR, lab, lcd)
    model7.add_constraint(consts.EQUAL_LENGTH, lab, lcd)
    pkg.props.save_model(model7, obj2)

    result = pkg.convert.resolve_and_update(obj2)
    assert result.ok, f"solve linea-linea fallito: {result.message}"
    model8 = pkg.props.load_model(obj2)
    pa, pb = model8.points[a], model8.points[b]
    pc, pd = model8.points[c], model8.points[d]
    v1 = (pb.u - pa.u, pb.v - pa.v)
    v2 = (pd.u - pc.u, pd.v - pc.v)
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    assert abs(dot) < 1e-6, f"perpendicolarità non applicata: dot={dot}"
    len1, len2 = math.hypot(*v1), math.hypot(*v2)
    assert abs(len1 - len2) < 1e-6, f"lunghezze diverse: {len1} vs {len2}"
    print("OK: sketch_cad vincoli tra due linee")

    # Slice 6: quote — layout e modifica del valore via operatore (dialog)
    model9 = pkg.props.load_model(obj2)
    pa, pb = model9.points[a], model9.points[b]
    lab_len = math.hypot(pb.u - pa.u, pb.v - pa.v)
    d_cid = model9.add_constraint(consts.DISTANCE, lab, value=lab_len)
    pkg.props.save_model(model9, obj2)
    result = pkg.convert.resolve_and_update(obj2)
    assert result.ok, f"solve con quota fallito: {result.message}"

    layouts = dict(pkg.core.dims.iter_layouts(pkg.props.load_model(obj2)))
    assert d_cid in layouts, "layout della quota non generato"
    assert len(layouts[d_cid].segments) == 5, "quota lineare incompleta"

    bpy.ops.sketch_cad.set_dimension_value(constraint_id=d_cid, distance=2.0)
    model10 = pkg.props.load_model(obj2)
    pa, pb = model10.points[a], model10.points[b]
    new_len = math.hypot(pb.u - pa.u, pb.v - pa.v)
    assert abs(new_len - 2.0) < 1e-6, f"valore quota non applicato: {new_len}"
    pc, pd = model10.points[c], model10.points[d]
    other_len = math.hypot(pd.u - pc.u, pd.v - pc.v)
    assert abs(other_len - 2.0) < 1e-6, "EQUAL_LENGTH non ha seguito la quota"
    print("OK: sketch_cad quote interattive")

    # Slice 7: cerchi (estrusione cilindro + vincolo raggio) e archi (profilo misto)
    bpy.ops.sketch_cad.new_sketch()
    obj3 = bpy.context.view_layer.objects.active
    model11 = pkg.props.load_model(obj3)
    ctr = model11.add_point(0.0, 0.0)
    circle_id = model11.add_circle(ctr, 1.5)
    pkg.props.save_model(model11, obj3)
    n = pkg.convert.rebuild_profile_mesh(obj3)
    assert n == 1, f"il cerchio non e diventato profilo: {n}"
    assert len(obj3.data.polygons) == 1
    assert len(obj3.data.vertices) == 48, "disco non tessellato a 48 vertici"

    bpy.ops.sketch_cad.extrude()
    solid3 = bpy.context.view_layer.objects.active
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_mesh = solid3.evaluated_get(depsgraph).data
    # cilindro: base + 48 lati + top
    assert len(eval_mesh.polygons) == 50, \
        f"attese 50 facce dal cilindro, trovate {len(eval_mesh.polygons)}"

    model12 = pkg.props.load_model(obj3)
    rad_cid = model12.add_constraint(consts.RADIUS, circle_id, value=2.0)
    pkg.props.save_model(model12, obj3)
    result = pkg.convert.resolve_and_update(obj3)
    assert result.ok, f"solve con raggio fallito: {result.message}"
    model13 = pkg.props.load_model(obj3)
    assert abs(model13.circles[circle_id].radius - 2.0) < 1e-6, \
        "raggio non aggiornato dal solver"
    layouts = dict(pkg.core.dims.iter_layouts(model13))
    assert layouts[rad_cid].text == "R2.00", "quota raggio mancante"

    # mezzaluna: linea + arco = profilo chiuso di due punti
    bpy.ops.sketch_cad.new_sketch()
    obj4 = bpy.context.view_layer.objects.active
    model14 = pkg.props.load_model(obj4)
    ctr2 = model14.add_point(0.0, 0.0)
    pa2 = model14.add_point(-1.0, 0.0)
    pb2 = model14.add_point(1.0, 0.0)
    model14.add_line(pa2, pb2)
    model14.add_arc(ctr2, pb2, pa2)  # semicerchio superiore
    pkg.props.save_model(model14, obj4)
    n = pkg.convert.rebuild_profile_mesh(obj4)
    assert n == 1, f"profilo misto linea+arco non riconosciuto: {n}"
    assert len(obj4.data.vertices) > 4, "arco non tessellato nella mesh"
    print("OK: sketch_cad cerchi e archi")

    # Slice 8: trim — cerchio + corda esatta, rimuovo la metà superiore:
    # il taglio si aggancia (merge) agli endpoint della corda → mezzaluna chiusa
    bpy.ops.sketch_cad.new_sketch()
    obj5 = bpy.context.view_layer.objects.active
    model15 = pkg.props.load_model(obj5)
    ctr3 = model15.add_point(0.0, 0.0)
    ca = model15.add_point(-1.0, 0.0)
    cb = model15.add_point(1.0, 0.0)
    model15.add_line(ca, cb)
    circ2 = model15.add_circle(ctr3, 1.0)
    pkg.props.save_model(model15, obj5)

    model16 = pkg.props.load_model(obj5)
    assert pkg.core.trim.trim_at(model16, circ2, 0.0, 1.0), "trim fallito"
    pkg.props.save_model(model16, obj5)
    n = pkg.convert.rebuild_profile_mesh(obj5)
    assert not model16.circles and len(model16.arcs) == 1, "cerchio non convertito in arco"
    new_arc = next(iter(model16.arcs.values()))
    assert {new_arc.start, new_arc.end} == {ca, cb}, "merge dei punti di taglio mancato"
    assert n == 1, f"la mezzaluna post-trim non chiude un profilo: {n}"
    print("OK: sketch_cad trim con merge dei tagli")

    # Slice 9: sketch sulla faccia top di un cubo + cut/join booleani
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    cube = bpy.context.view_layer.objects.active
    matrix = pkg.ops.sketch.sketch_matrix_for_face(
        Vector((0.0, 0.0, 1.0)), Vector((0.0, 0.0, 1.0)))
    assert (matrix.col[2].to_3d() - Vector((0.0, 0.0, 1.0))).length < 1e-6, \
        "matrice sketch-su-faccia: +Z deve coincidere con la normale"

    bpy.ops.sketch_cad.new_sketch()
    sk = bpy.context.view_layer.objects.active
    sk.matrix_world = matrix
    sk.sketch_cad.target_object = cube
    model17 = pkg.props.load_model(sk)
    hole_ctr = model17.add_point(0.0, 0.0)
    model17.add_circle(hole_ctr, 0.5)
    pkg.props.save_model(model17, sk)

    # estrusione verso l'interno + modificatore Boolean NATIVO sul bersaglio:
    # è il workflow utente dal modello "sketch sempre 2D"
    # altezza negativa = estrusione verso l'interno (dentro il cubo)
    sk.sketch_cad.default_height = -0.2
    bpy.ops.sketch_cad.extrude()
    sk_solid = bpy.context.view_layer.objects.active
    assert pkg.convert.linked_source(sk_solid) == sk, "mesh estrusa non collegata"
    assert len(sk.modifiers) == 0, "lo sketch deve restare un puro disegno 2D"
    assert sk.sketch_cad.profiles[0].height < 0, "altezza negativa non applicata"

    bool_mod = cube.modifiers.new("Boolean", 'BOOLEAN')
    bool_mod.operation = 'DIFFERENCE'
    bool_mod.object = sk_solid
    depsgraph = bpy.context.evaluated_depsgraph_get()
    n_faces = len(cube.evaluated_get(depsgraph).data.polygons)
    assert n_faces > 6, f"il taglio non ha inciso il cubo: {n_faces} facce"
    print("OK: sketch_cad sketch su faccia + boolean nativo sulla mesh estrusa")

    # Slice 10: snap topologici — scenario bug002 del TODO: il punto medio
    # vincolato resta agganciato quando il solver muove la linea
    bpy.ops.sketch_cad.new_sketch()
    obj6 = bpy.context.view_layer.objects.active
    model18 = pkg.props.load_model(obj6)
    sa = model18.add_point(0.0, 0.0)
    sb = model18.add_point(4.0, 0.0)
    s_line = model18.add_line(sa, sb)
    s_mid = model18.add_point(2.0, 0.0)
    s_top = model18.add_point(2.0, 3.0)
    model18.add_line(s_mid, s_top)
    model18.add_constraint(consts.MIDPOINT, s_mid, s_line)
    pkg.props.save_model(model18, obj6)

    result = pkg.convert.resolve_and_update(obj6, dragged={sb: (8.0, 2.0)})
    assert result.ok, f"solve con midpoint fallito: {result.message}"
    model19 = pkg.props.load_model(obj6)
    pa, pb, pm = model19.points[sa], model19.points[sb], model19.points[s_mid]
    assert abs(pm.u - (pa.u + pb.u) / 2) < 1e-6, "punto medio staccato dalla linea"
    assert abs(pm.v - (pa.v + pb.v) / 2) < 1e-6
    assert len(model19.constraints) == 1, "vincolo midpoint non persistito"
    print("OK: sketch_cad snap topologici (midpoint vincolato)")

    # Slice 11: parametri di scena — due sketch pilotati dallo stesso parametro
    scene = bpy.context.scene
    prm = scene.sketch_cad_params.add()
    prm.name = "spessore"
    prm.value = 1.0

    def _sketch_with_bound_line():
        bpy.ops.sketch_cad.new_sketch()
        sk_obj = bpy.context.view_layer.objects.active
        m = pkg.props.load_model(sk_obj)
        pa = m.add_point(0.0, 0.0)
        pb = m.add_point(4.0, 0.0)
        line_id = m.add_line(pa, pb)
        cid = m.add_constraint(consts.DISTANCE, line_id, value=4.0)
        m.constraints[cid].param = "spessore"
        pkg.props.save_model(m, sk_obj)
        result = pkg.convert.resolve_and_update(sk_obj)
        assert result.ok, f"solve con parametro fallito: {result.message}"
        return sk_obj, pa, pb, cid

    def _length(sk_obj, pa, pb):
        m = pkg.props.load_model(sk_obj)
        return math.hypot(m.points[pb].u - m.points[pa].u,
                          m.points[pb].v - m.points[pa].v)

    sk1, a1, b1, cid1 = _sketch_with_bound_line()
    sk2, a2, b2, _ = _sketch_with_bound_line()
    assert abs(_length(sk1, a1, b1) - 1.0) < 1e-6, "parametro non applicato"
    assert abs(_length(sk2, a2, b2) - 1.0) < 1e-6

    # il cambio del parametro propaga a TUTTI gli sketch (update callback)
    prm = scene.sketch_cad_params[0]
    prm.value = 2.5
    assert abs(_length(sk1, a1, b1) - 2.5) < 1e-6, "propagazione fallita su sk1"
    assert abs(_length(sk2, a2, b2) - 2.5) < 1e-6, "propagazione fallita su sk2"

    # la rimozione slega le quote senza toccare la geometria
    bpy.ops.sketch_cad.remove_param(param_name="spessore")
    assert len(scene.sketch_cad_params) == 0
    m_check = pkg.props.load_model(sk1)
    bound = m_check.constraints[cid1]
    assert bound.param == "", "quota non slegata dopo la rimozione del parametro"
    assert abs(bound.value - 2.5) < 1e-6, "valore perso nello slegamento"
    print("OK: sketch_cad parametri condivisi tra sketch")

    # Slice 12: espressioni — parametro derivato e quota con espressione
    prm_base = scene.sketch_cad_params.add()
    prm_base.name = "base"
    prm_base.value = 2.0
    prm_derived = scene.sketch_cad_params.add()
    prm_derived.name = "doppio"
    prm_derived.expression = "base * 2"  # il callback ricalcola subito
    assert abs(scene.sketch_cad_params["doppio"].value - 4.0) < 1e-9, \
        "parametro derivato non calcolato"

    sk3, a3, b3, cid3 = _sketch_with_bound_line()  # legato a "spessore" (sparito)
    m_expr = pkg.props.load_model(sk3)
    m_expr.constraints[cid3].param = "base + 1"
    pkg.props.save_model(m_expr, sk3)
    result = pkg.convert.resolve_and_update(sk3)
    assert result.ok
    assert abs(_length(sk3, a3, b3) - 3.0) < 1e-6, "espressione quota non applicata"

    # cambio base → derivato e quota seguono
    scene.sketch_cad_params["base"].value = 3.0
    assert abs(scene.sketch_cad_params["doppio"].value - 6.0) < 1e-9, \
        "derivato non aggiornato"
    assert abs(_length(sk3, a3, b3) - 4.0) < 1e-6, "quota con espressione non propagata"

    # rename via operatore: aggiorna espressioni di parametri e quote
    bpy.ops.sketch_cad.edit_param(old_name="base", new_name="larghezza",
                                  expression="")
    assert scene.sketch_cad_params["doppio"].expression == "larghezza * 2", \
        "rename non propagato all'espressione del derivato"
    m_after = pkg.props.load_model(sk3)
    assert m_after.constraints[cid3].param == "larghezza + 1", \
        "rename non propagato all'espressione della quota"
    scene.sketch_cad_params["larghezza"].value = 5.0
    assert abs(_length(sk3, a3, b3) - 6.0) < 1e-6, "catena rotta dopo il rename"
    print("OK: sketch_cad espressioni e parametri derivati")

    # Slice 14: lo sketch resta 2D, l'estrusione è una mesh separata
    bpy.ops.sketch_cad.new_sketch()
    sk_src = bpy.context.view_layer.objects.active
    assert any(c.name == "Sketches" for c in sk_src.users_collection), \
        "lo sketch deve nascere nella collection Sketches"
    model20 = pkg.props.load_model(sk_src)
    c_ctr = model20.add_point(0.0, 0.0)
    c_id = model20.add_circle(c_ctr, 1.5)
    pkg.props.save_model(model20, sk_src)

    bpy.ops.sketch_cad.extrude()
    linked = bpy.context.view_layer.objects.active
    assert linked != sk_src, "l'estrusione deve creare un oggetto separato"
    assert pkg.convert.linked_source(linked) == sk_src, "sorgente non tracciata"
    assert all(c.name != "Sketches" for c in linked.users_collection), \
        "la mesh estrusa non deve stare in Sketches"
    assert sk_src.name in bpy.data.collections["Sketches"].objects
    assert sk_src.display_type != 'WIRE', \
        "lo sketch deve restare shaded (l'area dei profili è l'evidenziazione)"
    assert sk_src.hide_get(), "lo sketch deve nascondersi dopo l'estrusione"
    assert len(sk_src.modifiers) == 0, "lo sketch deve restare un puro disegno 2D"

    # navigazione bidirezionale: Modifica sketch ⇄ Torna alla mesh
    # (visibilità mutuamente esclusiva: o lo sketch o il pezzo)
    bpy.ops.sketch_cad.edit_linked_sketch()
    assert not sk_src.hide_get(), "Modifica sketch non ha mostrato lo sketch"
    assert linked.hide_get(), "la mesh deve nascondersi mentre si edita lo sketch"
    assert bpy.context.view_layer.objects.active == sk_src

    # auto-riparazione: una mesh finita in Sketches (file vecchi) viene spostata
    for coll in list(linked.users_collection):
        coll.objects.unlink(linked)
    bpy.data.collections["Sketches"].objects.link(linked)

    bpy.ops.sketch_cad.back_to_linked()
    assert sk_src.hide_get(), "Torna alla mesh non ha nascosto lo sketch"
    assert not linked.hide_get(), "Torna alla mesh non ha rimostrato la mesh"
    assert bpy.context.view_layer.objects.active == linked
    assert all(c.name != "Sketches" for c in linked.users_collection), \
        "auto-riparazione collection mancata"

    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_faces = len(linked.evaluated_get(depsgraph).data.polygons)
    assert eval_faces == 50, f"la mesh estrusa non mostra il cilindro: {eval_faces}"

    # parametrico: cambio il raggio dello sketch → la mesh segue (depsgraph)
    model21 = pkg.props.load_model(sk_src)
    model21.circles[c_id].radius = 2.5
    pkg.props.save_model(model21, sk_src)
    pkg.convert.rebuild_profile_mesh(sk_src)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    xmax = max(v.co.x for v in linked.evaluated_get(depsgraph).data.vertices)
    assert abs(xmax - 2.5) < 1e-4, f"mesh estrusa non aggiornata: xmax={xmax}"

    # consolida: mesh pura, lo sketch (default) resta
    bpy.ops.sketch_cad.consolidate()
    assert len(linked.modifiers) == 0, "modificatori non applicati dal consolida"
    assert len(linked.data.polygons) == 50, "geometria non baked"
    assert sk_src.name in bpy.data.objects, "sketch eliminato nonostante keep"

    # seconda estrusione, poi consolida senza conservare lo sketch
    src_name = sk_src.name
    bpy.context.view_layer.objects.active = sk_src
    bpy.ops.sketch_cad.extrude()
    solid2 = bpy.context.view_layer.objects.active
    assert solid2 != linked, "la seconda estrusione deve creare una nuova mesh"
    bpy.ops.sketch_cad.consolidate(keep_sketch=False)
    assert len(solid2.modifiers) == 0
    assert src_name not in bpy.data.objects, \
        "lo sketch doveva essere eliminato dal consolida senza keep"
    print("OK: sketch_cad mesh estrusa separata + consolida")

    # Slice 15: snap topologico su cerchio — il punto vincolato segue
    bpy.ops.sketch_cad.new_sketch()
    obj7 = bpy.context.view_layer.objects.active
    model22 = pkg.props.load_model(obj7)
    ctr7 = model22.add_point(0.0, 0.0)
    circ7 = model22.add_circle(ctr7, 2.0)
    pq = model22.add_point(2.0, 0.0)  # sul quadrante destro
    away = model22.add_point(5.0, 0.0)
    model22.add_line(pq, away)
    created = pkg.core.snap.apply_constraints(
        model22, pq, pkg.core.snap.QUADRANT, [('CIRCLE', circ7)])
    assert created == 1, "vincolo punto-su-cerchio non creato dallo snap"
    rad_cid7 = model22.add_constraint(consts.RADIUS, circ7, value=3.0)
    pkg.props.save_model(model22, obj7)
    result = pkg.convert.resolve_and_update(obj7)
    assert result.ok, f"solve punto-su-cerchio fallito: {result.message}"
    model23 = pkg.props.load_model(obj7)
    dist = math.hypot(model23.points[pq].u - model23.points[ctr7].u,
                      model23.points[pq].v - model23.points[ctr7].v)
    assert abs(dist - 3.0) < 1e-6, "il punto non e rimasto sul cerchio allargato"
    # le intersezioni del modello vedono linea × cerchio
    hits = pkg.core.intersect.intersections(model23)
    assert len(hits) >= 1, "intersezioni linea-cerchio non trovate"
    print("OK: sketch_cad snap evoluto (punto su cerchio + intersezioni)")

    # Slice 16: curve di Bézier — profilo misto estrudibile + tangenza
    bpy.ops.sketch_cad.new_sketch()
    obj9 = bpy.context.view_layer.objects.active
    model24 = pkg.props.load_model(obj9)
    bp1 = model24.add_point(0.0, 0.0)
    bh1 = model24.add_point(1.0, 2.0)
    bh2 = model24.add_point(3.0, 2.0)
    bp2 = model24.add_point(4.0, 0.0)
    cubic_id = model24.add_cubic(bp1, bh1, bh2, bp2)
    base_line = model24.add_line(bp1, bp2)
    pkg.props.save_model(model24, obj9)
    n = pkg.convert.rebuild_profile_mesh(obj9)
    assert n == 1, f"profilo linea+curva non riconosciuto: {n}"
    assert len(obj9.data.vertices) > 10, "curva non tessellata nella mesh"

    bpy.ops.sketch_cad.extrude()
    solid9 = bpy.context.view_layer.objects.active
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_faces = len(solid9.evaluated_get(depsgraph).data.polygons)
    assert eval_faces > 20, f"estrusione del profilo curvo: {eval_faces} facce"

    # tangenza cubica-linea nel punto condiviso bp2
    model25 = pkg.props.load_model(obj9)
    model25.add_constraint(consts.TANGENT, cubic_id, base_line)
    pkg.props.save_model(model25, obj9)
    result = pkg.convert.resolve_and_update(obj9)
    assert result.ok, f"solve tangente fallito: {result.message}"
    model26 = pkg.props.load_model(obj9)
    pp2 = model26.points[bp2]
    pc2 = model26.points[bh2]
    la = model26.points[model26.lines[base_line].a]
    lb = model26.points[model26.lines[base_line].b]
    cross = ((lb.u - la.u) * (pc2.v - pp2.v)
             - (lb.v - la.v) * (pc2.u - pp2.u))
    assert abs(cross) < 1e-6, "tangenza non applicata (maniglia non allineata)"
    print("OK: sketch_cad curve di Bézier + tangenza")

    # Slice 17: proietta geometria — un lato del cubo diventa linea bloccata
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    cube2 = bpy.context.view_layer.objects.active
    matrix = pkg.ops.sketch.sketch_matrix_for_face(
        Vector((0.0, 0.0, 1.0)), Vector((0.0, 0.0, 1.0)))
    bpy.ops.sketch_cad.new_sketch()
    sk_proj = bpy.context.view_layer.objects.active
    sk_proj.matrix_world = matrix
    sk_proj.sketch_cad.target_object = cube2

    model27 = pkg.props.load_model(sk_proj)
    # lato della faccia top del cubo: da (-1,-1,1) a (1,-1,1) in world
    pkg.ops.project.project_world_segment(
        sk_proj, model27, (-1.0, -1.0, 1.0), (1.0, -1.0, 1.0))
    pkg.props.save_model(model27, sk_proj)
    result = pkg.convert.resolve_and_update(sk_proj)
    assert result.ok, f"solve con geometria proiettata fallito: {result.message}"

    model28 = pkg.props.load_model(sk_proj)
    assert len(model28.lines) == 1, "linea proiettata mancante"
    fixed = [c for c in model28.constraints.values()
             if c.type == consts.FIXED]
    assert len(fixed) == 2, "i punti proiettati devono essere bloccati"
    line27 = next(iter(model28.lines.values()))
    pa27 = model28.points[line27.a]
    pb27 = model28.points[line27.b]
    # nello spazio sketch (robusto al twist della matrice attorno alla
    # normale): lato parallelo, a distanza 1 dal centro, lungo 2
    assert abs(pa27.v - pb27.v) < 1e-6, "lato proiettato non parallelo"
    assert abs(abs(pa27.v) - 1.0) < 1e-6, "quota del lato proiettato errata"
    length27 = math.hypot(pb27.u - pa27.u, pb27.v - pa27.v)
    assert abs(length27 - 2.0) < 1e-6, "lunghezza del lato proiettato errata"
    before27 = (pa27.u, pa27.v)

    # il drag di un punto bloccato non lo muove
    result = pkg.convert.resolve_and_update(
        sk_proj, dragged={line27.a: (5.0, 5.0)})
    assert result.ok
    model29 = pkg.props.load_model(sk_proj)
    after27 = (model29.points[line27.a].u, model29.points[line27.a].v)
    assert (abs(after27[0] - before27[0]) < 1e-6
            and abs(after27[1] - before27[1]) < 1e-6), \
        "il punto proiettato (bloccato) non deve muoversi"
    print("OK: sketch_cad proietta geometria (riferimenti bloccati)")

    # Slice 18: linee di costruzione — escluse dai profili, round-trip nel .blend
    bpy.ops.sketch_cad.new_sketch()
    obj10 = bpy.context.view_layer.objects.active
    obj10_name = obj10.name
    model30 = pkg.props.load_model(obj10)
    pa30 = model30.add_point(0.0, 0.0)
    pb30 = model30.add_point(2.0, 0.0)
    pc30 = model30.add_point(1.0, 1.5)
    base30 = model30.add_line(pa30, pb30, construction=True)  # base di costruzione
    model30.add_line(pb30, pc30)
    model30.add_line(pc30, pa30)
    pkg.props.save_model(model30, obj10)
    n = pkg.convert.rebuild_profile_mesh(obj10)
    assert n == 0, f"il lato di costruzione doveva aprire il profilo: {n} profili"

    # round-trip del flag nel .blend
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    obj10 = bpy.data.objects[obj10_name]
    model31 = pkg.props.load_model(obj10)
    assert model31.lines[base30].construction, "flag construction non persistito"

    # toggle a geometria piena: il profilo chiude
    bpy.context.view_layer.objects.active = obj10
    model31.set_construction({base30}, value=False)
    pkg.props.save_model(model31, obj10)
    n = pkg.convert.rebuild_profile_mesh(obj10)
    assert n == 1, f"il triangolo pieno doveva chiudere un profilo: {n}"
    print("OK: sketch_cad linee di costruzione (escluse dai profili + round-trip)")

    # Slice 19: profili multipli (lato condiviso) con altezze individuali
    bpy.ops.sketch_cad.new_sketch()
    obj11 = bpy.context.view_layer.objects.active
    model32 = pkg.props.load_model(obj11)
    qa = model32.add_point(0.0, 0.0)
    qb = model32.add_point(2.0, 0.0)
    qc = model32.add_point(2.0, 2.0)
    qd = model32.add_point(0.0, 2.0)
    model32.add_line(qa, qb)
    model32.add_line(qb, qc)
    model32.add_line(qc, qd)
    model32.add_line(qd, qa)
    model32.add_line(qa, qc)  # diagonale → due triangoli (bug004)
    pkg.props.save_model(model32, obj11)
    n = pkg.convert.rebuild_profile_mesh(obj11)
    assert n == 2, f"i due triangoli con diagonale dovevano dare 2 profili: {n}"
    assert len(obj11.sketch_cad.profiles) == 2, "profili non sincronizzati"

    # altezze diverse per i due profili
    bpy.ops.sketch_cad.extrude()
    solid11 = bpy.context.view_layer.objects.active
    obj11.sketch_cad.profiles[0].height = 0.5
    obj11.sketch_cad.profiles[1].height = 1.5
    pkg.convert.rebuild_profile_mesh(obj11)
    depsgraph = bpy.context.evaluated_depsgraph_get()
    zs = {round(v.co.z, 3) for v in solid11.evaluated_get(depsgraph).data.vertices}
    assert 0.5 in zs and 1.5 in zs, f"altezze per-profilo non distinte: {zs}"

    # escludi un profilo → estrude solo l'altro
    obj11.sketch_cad.profiles[0].excluded = True
    n = pkg.convert.rebuild_profile_mesh(obj11)
    assert n == 1, f"il profilo escluso doveva sparire dalla mesh: {n}"
    depsgraph = bpy.context.evaluated_depsgraph_get()
    zs = {round(v.co.z, 3) for v in solid11.evaluated_get(depsgraph).data.vertices}
    assert 0.5 not in zs and 1.5 in zs, f"esclusione non applicata: {zs}"
    print("OK: sketch_cad profili multipli con altezze individuali ed esclusione")

    # Slice 20: Dividi — spezza una linea e rendi reale il punto medio di metà
    bpy.ops.sketch_cad.new_sketch()
    obj12 = bpy.context.view_layer.objects.active
    model33 = pkg.props.load_model(obj12)
    sa = model33.add_point(0.0, 0.0)
    sb = model33.add_point(4.0, 0.0)
    seg = model33.add_line(sa, sb)
    pkg.props.save_model(model33, obj12)

    model34 = pkg.props.load_model(obj12)
    assert pkg.core.split.split_at(model34, seg, 2.0, 0.0), "split fallito"
    assert seg not in model34.lines and len(model34.lines) == 2
    pkg.props.save_model(model34, obj12)
    # round-trip: le due metà persistono
    model35 = pkg.props.load_model(obj12)
    assert len(model35.lines) == 2, "metà non persistite nel .blend props"
    # il punto medio di una metà ora esiste come geometria reale
    left = min(model35.lines.values(),
               key=lambda l: min(model35.points[l.a].u, model35.points[l.b].u))
    mid = ((model35.points[left.a].u + model35.points[left.b].u) / 2,
           (model35.points[left.a].v + model35.points[left.b].v) / 2)
    assert mid == (1.0, 0.0), f"punto medio della metà errato: {mid}"
    print("OK: sketch_cad Dividi (split di linea con punto condiviso)")

    # Slice 21: Raccordo (fillet) di un angolo retto → arco tangente
    bpy.ops.sketch_cad.new_sketch()
    obj13 = bpy.context.view_layer.objects.active
    model36 = pkg.props.load_model(obj13)
    fa = model36.add_point(4.0, 0.0)
    fv = model36.add_point(0.0, 0.0)
    fb = model36.add_point(0.0, 4.0)
    model36.add_line(fa, fv)
    model36.add_line(fv, fb)
    pkg.props.save_model(model36, obj13)

    model37 = pkg.props.load_model(obj13)
    assert pkg.core.fillet.fillet_corner(model37, fv, 1.0), "fillet fallito"
    assert fv not in model37.points
    assert len(model37.lines) == 2 and len(model37.arcs) == 1
    pkg.props.save_model(model37, obj13)
    # round-trip: l'arco del raccordo persiste
    model38 = pkg.props.load_model(obj13)
    assert len(model38.arcs) == 1, "arco di raccordo non persistito"
    arc = next(iter(model38.arcs.values()))
    ctr = model38.points[arc.center]
    assert abs(ctr.u - 1.0) < 1e-6 and abs(ctr.v - 1.0) < 1e-6, "centro raccordo errato"
    print("OK: sketch_cad Raccordo/Smusso (fillet tangente)")

    # Slice 22: Mirror — copia speculare rispetto a un asse verticale
    bpy.ops.sketch_cad.new_sketch()
    obj14 = bpy.context.view_layer.objects.active
    model39 = pkg.props.load_model(obj14)
    axa = model39.add_point(0.0, -5.0)
    axb = model39.add_point(0.0, 5.0)
    axis = model39.add_line(axa, axb)        # asse verticale x=0
    la = model39.add_point(1.0, 0.0)
    lb = model39.add_point(3.0, 1.0)
    line = model39.add_line(la, lb)
    pkg.props.save_model(model39, obj14)

    model40 = pkg.props.load_model(obj14)
    n = pkg.core.mirror.mirror_entities(model40, axis, {line})
    assert n == 1, "mirror non ha creato la copia"
    pkg.props.save_model(model40, obj14)
    model41 = pkg.props.load_model(obj14)
    assert len(model41.lines) == 3, "copia speculare non persistita"
    coords = {(round(p.u, 4), round(p.v, 4)) for p in model41.points.values()}
    assert (-1.0, 0.0) in coords and (-3.0, 1.0) in coords, \
        "punti riflessi assenti"
    print("OK: sketch_cad Mirror (copia speculare rispetto a un asse)")

    # Slice 23: Revolve — profilo offset dall'asse Y → solido di rivoluzione
    bpy.ops.sketch_cad.new_sketch()
    obj15 = bpy.context.view_layer.objects.active
    model42 = pkg.props.load_model(obj15)
    # asse di rivoluzione = linea verticale x=0 (di costruzione)
    raxa = model42.add_point(0.0, -1.0)
    raxb = model42.add_point(0.0, 2.0)
    raxis = model42.add_line(raxa, raxb, construction=True)
    # profilo quadrato a destra dell'asse: x da 1 a 2, y da 0 a 1
    rp = [model42.add_point(1.0, 0.0), model42.add_point(2.0, 0.0),
          model42.add_point(2.0, 1.0), model42.add_point(1.0, 1.0)]
    for k in range(4):
        model42.add_line(rp[k], rp[(k + 1) % 4])
    pkg.props.save_model(model42, obj15)
    assert pkg.convert.rebuild_profile_mesh(obj15) == 1, "profilo da revolve mancante"

    bpy.ops.object.select_all(action='DESELECT')
    obj15.select_set(True)
    bpy.context.view_layer.objects.active = obj15
    revolve = pkg.ops.solidify.ensure_revolve(bpy.context, obj15, raxis)
    assert revolve is not None, "revolve non creato"
    assert any(m.type == 'SCREW' for m in revolve.modifiers), "Screw mancante"
    depsgraph = bpy.context.evaluated_depsgraph_get()
    rmesh = revolve.evaluated_get(depsgraph).data
    assert len(rmesh.vertices) > 0, "rivoluzione vuota"
    xs = [v.co.x for v in rmesh.vertices]
    zs = [v.co.z for v in rmesh.vertices]
    # rivoluzione attorno all'asse verticale: il profilo (x∈[1,2]) genera
    # un anello che spazia da -2 a 2 sia in X che in Z
    assert min(xs) < -1.5 and max(xs) > 1.5, f"X non revolto: [{min(xs)},{max(xs)}]"
    assert min(zs) < -1.5 and max(zs) > 1.5, f"Z non revolto: [{min(zs)},{max(zs)}]"
    print("OK: sketch_cad Revolve (solido di rivoluzione con Screw)")

    # Slice 24: Offset di un quadrato → loop parallelo + round-trip
    bpy.ops.sketch_cad.new_sketch()
    obj16 = bpy.context.view_layer.objects.active
    model43 = pkg.props.load_model(obj16)
    op = [model43.add_point(0.0, 0.0), model43.add_point(2.0, 0.0),
          model43.add_point(2.0, 2.0), model43.add_point(0.0, 2.0)]
    olines = {model43.add_line(op[k], op[(k + 1) % 4]) for k in range(4)}
    pkg.props.save_model(model43, obj16)

    model44 = pkg.props.load_model(obj16)
    n = pkg.core.offset.offset_lines(model44, olines, 0.5)
    assert n == 4, f"offset non creato: {n}"
    pkg.props.save_model(model44, obj16)
    model45 = pkg.props.load_model(obj16)
    assert len(model45.lines) == 8, "offset non persistito"
    coords = {(round(p.u, 4), round(p.v, 4)) for p in model45.points.values()}
    assert (-0.5, -0.5) in coords and (2.5, 2.5) in coords, "offset esterno errato"
    print("OK: sketch_cad Offset di profilo (loop parallelo)")

    # Slice 25: Pattern circolare di un cerchio attorno all'origine
    bpy.ops.sketch_cad.new_sketch()
    obj17 = bpy.context.view_layer.objects.active
    model46 = pkg.props.load_model(obj17)
    pctr = model46.add_point(2.0, 0.0)
    pcirc = model46.add_circle(pctr, 0.3)
    pkg.props.save_model(model46, obj17)

    model47 = pkg.props.load_model(obj17)
    n = pkg.core.pattern.circular_pattern(model47, {pcirc}, (0.0, 0.0), 4, 360.0)
    assert n == 3, f"pattern circolare: {n} copie"
    pkg.props.save_model(model47, obj17)
    model48 = pkg.props.load_model(obj17)
    assert len(model48.circles) == 4, "pattern non persistito"
    centers = {(round(model48.points[c.center].u, 3),
                round(model48.points[c.center].v, 3))
               for c in model48.circles.values()}
    assert centers == {(2.0, 0.0), (0.0, 2.0), (-2.0, 0.0), (0.0, -2.0)}, \
        f"centri pattern errati: {centers}"
    print("OK: sketch_cad Pattern circolare/lineare")

    # Slice 26: Export DXF — scrive un file e ne verifica il contenuto
    bpy.ops.sketch_cad.new_sketch()
    obj18 = bpy.context.view_layer.objects.active
    model49 = pkg.props.load_model(obj18)
    model49.add_line(model49.add_point(0.0, 0.0), model49.add_point(2.0, 0.0))
    model49.add_circle(model49.add_point(1.0, 1.0), 0.5)
    pkg.props.save_model(model49, obj18)

    dxf_path = Path(tempfile.gettempdir()) / "sketch_cad_smoke.dxf"
    dxf_path.unlink(missing_ok=True)
    bpy.ops.sketch_cad.export_dxf(filepath=str(dxf_path))
    assert dxf_path.exists(), "file DXF non creato"
    content = dxf_path.read_text(encoding="ascii")
    assert "ENTITIES" in content and "LINE" in content and "CIRCLE" in content
    assert content.rstrip().endswith("EOF"), "DXF non terminato correttamente"
    print("OK: sketch_cad Export DXF")


FUNCTIONAL_TESTS = {
    "sketch_cad": test_sketch_cad_persistenza,
}


def main():
    addon_ids = sorted(p.parent.name for p in ROOT.glob("*/blender_manifest.toml"))
    if not addon_ids:
        raise RuntimeError(f"Nessuna extension trovata in {ROOT}")

    bpy.context.preferences.extensions.repos.new(
        name=REPO_MODULE, module=REPO_MODULE, custom_directory=str(ROOT)
    )
    bpy.ops.extensions.repo_refresh_all()

    failures = []
    enabled = []
    for addon_id in addon_ids:
        module_name = f"bl_ext.{REPO_MODULE}.{addon_id}"
        if addon_utils.enable(module_name, default_set=False) is None:
            failures.append(addon_id)
            continue
        enabled.append((addon_id, module_name))
        print(f"OK: {addon_id} abilitata")

    for addon_id, module_name in enabled:
        functional = FUNCTIONAL_TESTS.get(addon_id)
        if functional is not None:
            functional(module_name)

    for _, module_name in enabled:
        addon_utils.disable(module_name, default_set=False)

    if failures:
        raise RuntimeError(f"Extension non abilitabili: {', '.join(failures)}")
    print(f"Smoke test superato ({len(addon_ids)} extension)")


main()

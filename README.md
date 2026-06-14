# blender-addons

Suite di addon (extensions) per Blender 5.1+. Una cartella = una extension
autocontenuta con il proprio `blender_manifest.toml`.

## Requisiti

- Blender 5.1+ con `blender` nel PATH (Python embedded 3.13)

## Struttura

```
blender-addons/
├── tools/              # script di sviluppo (mai inclusi negli zip)
│   ├── build.ps1       # validate + build di tutte le extensions → dist/
│   └── smoke_test.py   # test headless di registrazione
├── dist/               # zip generati (ignorato da git)
└── sketch_cad/         # addon: sketch 2D parametrici stile CAD
```

## Addon

| Addon | Stato | Descrizione |
|---|---|---|
| `sketch_cad` | Slice 9 | Sketch 2D parametrici con vincoli, dai quali ricavare solidi 3D |

## Sviluppo

### Setup one-time: repo locale in Blender

*Edit → Preferences → Get Extensions → Repositories → ＋ → Local Repository*,
con **Custom Directory** puntata alla root di questo repo. Ogni cartella con un
manifest valido appare come extension installata *in-place*: dopo una modifica
al codice basta disabilitare/riabilitare l'extension (o riavviare Blender).

### Test del core (pytest, senza Blender)

La logica geometrica vive in `<addon>/core/` senza dipendenze da `bpy`;
i test stanno in `tests/<addon>/` (fuori dai package, che importano bpy).
Python 3.13 perché py-slvs non ha ancora wheel cp314:

```powershell
uv run --no-project --python 3.13 --with pytest --with py-slvs pytest tests -q
```

### Smoke test headless

```powershell
blender --background --factory-startup --python-exit-code 1 --python tools/smoke_test.py
```

### Build degli zip

```powershell
.\tools\build.ps1               # tutti gli addon → dist/
.\tools\build.ps1 sketch_cad    # uno solo
```

## Roadmap sketch_cad

- [x] **Slice 0** — scheletro installabile + build + smoke test
- [x] **Slice 1** — "New Sketch" su piano XY, tool linea modale (snap endpoint, chiusura profilo), overlay GPU, persistenza nel .blend
- [x] **Slice 2** — profili chiusi → mesh-faccia → estrusione Geometry Nodes parametrica (Depth modificabile)
- [x] **Slice 3** — solver py-slvs (wheel cp313 bundled) + vincoli base (coincident, horizontal/vertical, distance), drag dei punti con ri-risoluzione live, glifi vincolo in viewport
- [x] **Slice 4** — selezione entità (click, Shift estende, A tutto) e cancellazione a cascata (linee dei punti rimossi, endpoint orfani, vincoli che le riferiscono)
- [x] **Slice 5** — vincoli tra due linee: parallelo, perpendicolare, lunghezze uguali, angolo (valore editabile in gradi)
- [x] **Slice 6** — quote in viewport: linee di misura con estensioni e tacchette, archi per gli angoli, testo allineato; "Modifica quota" col click sul testo
- [x] **Slice 7** — cerchi (centro+raggio, estrusione a cilindro, vincolo raggio) e archi (centro/inizio/fine CCW, profili misti linea+arco, coerenza via solver)
- [x] **Slice 8** — trim alle intersezioni (linee, cerchi→archi, archi; merge dei punti di taglio, non spezza l'entità intersecante), snap midpoint/griglia-Ctrl nel tool linea, quote lineari trascinabili
- [x] **Slice 9** — sketch sul piano di una faccia (raycast, sketch agganciato al bersaglio) + Taglia/Unisci come Boolean parametrici sul bersaglio
- [x] **Slice 10** — snap topologici: gli snap a punto medio e su linea creano i vincoli Punto medio / Punto su linea (i punti restano agganciati quando il solver muove la geometria); Muovi punto con magnetismo e aggancio al rilascio
- [x] **Slice 11** — parametri di scena: tabella nome→valore condivisa da tutti gli sketch del file, quote legabili dal dialog Modifica quota; il cambio di un parametro propaga ovunque; rename aggiorna i binding, la rimozione slega le quote senza toccare la geometria
- [x] **Slice 12** — espressioni: quote e parametri accettano `base*2 + 0.5` (valutatore AST con whitelist: aritmetica, pi, sqrt/abs/min/max); parametri derivati valutati in ordine di dipendenza con cicli rilevati; il rename riscrive i nomi dentro tutte le espressioni
- [x] **Slice 13** — sketch → mesh: "Crea mesh collegata" (oggetto che segue lo sketch in tempo reale via Object Info GN; lo sketch si nasconde nella collection Sketches, navigazione con "Modifica sketch" ⇄ "Torna alla mesh") e "Consolida" (bake esplicito a mesh pura, con o senza conservare lo sketch); avviso in edit mode sugli sketch
- [x] **Slice 14** — modello "sketch sempre 2D": l'estrusione crea direttamente la mesh separata e collegata (lo sketch non ospita mai il solido — niente modificatori sullo sketch); "Mesh collegata" assorbita da "Estrudi profilo"; Profondità visibile da entrambi i pannelli; i file pre-0.14 migrano al primo Estrudi; Taglia/Unisci rimossi — per le booleane si usa il modificatore Boolean nativo di Blender sulla mesh estrusa (parametrico by design)
- [x] **Slice 15** — snap evoluto: intersezioni (con doppio vincolo "punto su…": il punto resta all'incrocio), quadranti e metà arco, proiezione su cerchio (vincolo Punto su cerchio), snap unificato in tutti i tool e in Muovi punto, etichetta del tipo di snap nello status bar
- [x] **Slice 16** — curve di Bézier: tool a 4 click (inizio, fine, maniglie) con guide, profili misti linea/arco/curva estrudibili, drag dei punti di controllo, vincolo Tangente (curva-linea e arco-linea nel punto condiviso); trim sulle curve fuori scope
- [x] **Slice 17** — proietta geometria (stile Fusion): click su lati/vertici di mesh 3D → entità nello sketch bloccate col nuovo vincolo "Bloccato" (punti viola, immuni al drag): riferimenti per snap, vincoli e quote verso i solidi esistenti
- [x] **Slice 18** — linee di costruzione: flag `construction` su tutte le entità (tratteggiate in viewport, escluse dai profili ma attive per snap e vincoli); toggle `C` nei tool di disegno e operatore per convertire la selezione
- [x] **Slice 19** — profili multipli: riconoscimento delle facce di un grafo planare (regioni che condividono un lato/vertice, es. due triangoli con la diagonale); estrusione di tutti i profili con **altezza per-profilo** (attributo per-faccia → Geometry Nodes) ed esclusione singola; lista profili nel pannello
- [x] **Slice 20** — Dividi (split/break): spezza una linea o un arco nel punto cliccato in due entità reali con un punto condiviso (eredita il flag costruzione, rimuove i vincoli dell'entità divisa); così il "punto medio di metà segmento" diventa geometria vera
- [x] **Slice 21** — Raccordo (fillet) e Smusso (chamfer): click sul vertice tra due linee → arco tangente (fillet, raggio) o segmento (chamfer, distanza); i lati si accorciano ai punti di tangenza, il vertice vivo sparisce
- [x] **Slice 22** — Simmetria/Mirror: operazione **Specchia** (copia speculare delle entità selezionate rispetto a un asse) e **vincolo Simmetrico** parametrico tra due punti rispetto a una linea (`addSymmetricLine` è rotto in questo build di py-slvs → decomposto in midpoint-su-asse + perpendicolarità)
- [x] **Slice 23** — Rivoluzione (revolve): solido di rivoluzione attorno a una linea-asse dello sketch, via modificatore Screw nativo (asse = Empty orientato lungo la linea, parented allo sketch); angolo e passi parametrici sul modificatore; mesh separata e collegata come l'estrusione
- [x] **Slice 24** — Offset di profilo: copia parallela di un loop chiuso di linee selezionato a distanza d (positiva=esterno, negativa=interno); ogni lato traslato lungo la normale, nuovi vertici per intersezione dei lati adiacenti (loop di sole linee; concavità auto-intersecanti non ripulite)
- [x] **Slice 25** — Pattern (serie): ripetizione delle entità selezionate in **serie lineare** (conteggio + passo X/Y) o **circolare** (click sul centro, conteggio + angolo totale); traslazione/rotazione conservano il verso (gli archi non si invertono)
- [x] **Slice 26** — Export DXF: esporta il profilo 2D dello sketch (LINE/CIRCLE/ARC, curve come segmenti) in DXF ASCII per officina/laser; geometria di costruzione su layer `CONSTRUCTION` separato

**Punto 4 completato** — fillet/chamfer, mirror, revolve, offset, pattern, DXF.

Roadmap base completata. Prossime direzioni possibili: fillet/chamfer 2D,
pattern (lineari/circolari), offset di profilo, export DXF, drag del raggio,
revolve oltre all'estrusione.

# TODO

## Bug (priorità alta)

- ✅ **Risolto (Slice 10)** — Come vedi nell'immagine, ho disegnato un primo segmento, poi, partendo dal suo punto medio, ne ho disegnato un altro. Se provo a disegnare un segmento dalla metà del segmento già diviso non riesco (il segmento in rosso è quello che avrei voluto disegnare)
  → *ora esiste lo snap "su linea": si può partire da un punto qualsiasi di un segmento (marker azzurro piccolo), con vincolo "Punto su linea" automatico*
![bug001](..\static\images\bug001.png)

- ✅ **Risolto (Slice 10)** — Quando si inserisce un vincolo che comprende un segmento creato a partire dal punto medio di un altro segmento, questo non reta agganciato al punto medio (vedi cerchi in rosso)
  → *lo snap al punto medio ora crea il vincolo "Punto medio": il punto resta agganciato anche quando il solver muove la linea*
![bug002a](..\static\images\bug002a.png)
![bug002b](..\static\images\bug002b.png)

- ✅ **Risolto (Slice 10)** — Quando disegno una linea partendo dal punto medio di un segmento e poi successivamento muovo il vertice, questo non resta agganciato e si muove liberamente.
  → *stesso fix: il vincolo "Punto medio" tiene il punto al suo posto durante il drag*

- ✅ **Risolto (Slice 15, a737880)** — Quando creo un profilo chiuso nello sketch e poi lo estrudo, tornando allo scketch non è più evidenziata l'area del profilo chiuso
![bug003](..\static\images\bug003.png)
  → *lo sketch non passa più a wireframe dopo l'estrusione: l'area shaded dei profili resta visibile (e "Modifica sketch" ripara gli sketch dei file vecchi)*

- 🔜 **Diventa la feature "Dividi" (punto 3 qui sotto)** — Disegnando B dal punto medio di A, il segmento A NON si divide in A' e A'': il punto medio è un punto *vincolato sopra* A, che resta un'unica entità (è ciò che mantiene la parametricità). Per questo "il punto medio di A'" non esiste. Soluzione: operatore esplicito **Dividi** (lo Split/Break dei CAD) — vedi sotto.

- ✅ **Risolto (Slice 18, 8234733)** — Errore funzionalità "Curva"
![err001](..\static\images\err001.png)
  → *`NameError: '_snap_suffix' is not defined`: la funzione era referenziata dal tool Curva ma mai definita (il tool Linea usava un'espressione inline). Lo Slice 18 l'ha promossa a funzione di modulo (con `_construction_suffix`), usata da tutti e 4 i tool. Lo smoke non lo coglieva: esercita le API del model, non i modali*

- ✅ **Risolto (Slice 19)** — Se vengono creati due o più profili chiusi (come in foto), permettere l'estrusione di tutti i profili con la possibilità di applicare e/o modificare il valore in altezza per ciascuno
![bug004](..\static\images\bug004.png)
  → *(a) riconoscimento delle facce minime di un grafo planare (regioni che condividono lato/vertice: due triangoli con la diagonale → 2 profili). (b) altezza per-profilo via attributo per-faccia letto dal Geometry Nodes, con lista profili nel pannello (altezza editabile + escludi). Chiude anche la voce "lista profili rimovibili"*

## Migliorie (priorità media)

- ✅ **Risolto (Slice 10)** — Aggiungere lo snap dei vertici anche quando si spostano tramite la funzione "Muovi punto"
  → *magnetismo verso punti e punti medi durante il drag; al rilascio su uno snap viene creato il vincolo (Coincidenti / Punto medio)*

- ✅ **Risolto (541ddd7)** — Visualizzare le quote anche per il cerchio e l'arco quando si seleziona "Raggio"
  → *era un bug del filtro overlay: le quote raggio ora si disegnano (linea radiale + testo R…)*

- ✅ **Risolto (Slice 16)** — Aggiungere le curve come elemento nativo dello sketch
  → *curve di Bézier: tool "Curva" a 4 click (inizio, fine, due maniglie) con guide; partecipano ai profili (estrudibili), alla selezione/cancellazione e al drag dei punti; vincolo "Tangente" curva-linea e arco-linea nel punto condiviso. Fuori scope (dichiarato): trim su/con le curve*

- ✅ **Risolto (Slice 15, a737880)** — Ingrandire il font delle dimensioni
  → *13 → 16 px (costante FONT_SIZE in overlay.py)*

- ✅ **Risolto (Slice 19)** — Aggiungere una lista di tutti i profili chiusi con la possibilità di rimuoverli
  → *lista profili nel pannello con altezza editabile e interruttore "escludi" per ciascuno*

- Aggiungere una ricerca parametri nella sezione parametri

## Nuove funzionalità (**prima di implementarle ragioniamo assieme**) (priorità bassa)

- ✅ **Risolto (Slice 11 + 12)** — Aggiungere la gestione parametrica con la possibilità di assegnare lo stesso parametro a più dimensioni della geometria
  → *tabella parametri per scena (pannello "Parametri"); le quote si legano dal dialog Modifica quota; cambio → propagazione a tutti gli sketch. Con le espressioni: quote tipo `base*2+0.5` e parametri derivati (`doppio = base*2`) con dipendenze e cicli gestiti*

- ✅ **Risolto (Slice 13)** — Implementare la conversione da scketch a mesh di Blender nativa. Le modifiche fatte sullo sketch dovranno riflettersi sulla mesh nativa. Tutte le operazioni di modifica eseguite sulla mesh nativa, dovranno poter essere modificate (nei loro parametri) e/o cancellate (ritornando alla situazione pre-modifica)
  → *"Crea mesh collegata": oggetto mesh che segue lo sketch in tempo reale (modifiche sketch → riflesse); le operazioni sulla mesh = modificatori Blender (parametrici e cancellabili by design). "Consolida": bake esplicito a mesh pura per l'edit mode libero. Nota concordata: le modifiche manuali in edit mode non sono riparametrizzabili (limite di Blender, non aggirabile) — per quelle si consolida prima*

### Piano concordato (2026-06-12) — in ordine di lavoro

1. ✅ **Risolto (Slice 17)** — **Proietta geometria (stile Fusion "project geometry")**
   Operatore "Proietta": click su un lato o un vertice di una mesh 3D esistente (es. il solido sotto uno sketch-su-faccia) → l'elemento viene proiettato sul piano dello sketch e diventa una *entità vera* dello sketch (linea/punto), **bloccata** con un nuovo vincolo "Bloccato" (il riferimento non si muove). Da lì: snap, vincoli e quote verso il solido esistente.
   → *implementato: tool modale con priorità vertice > lato, merge dei punti condivisi (lati adiacenti riusano il vertice), punti bloccati in viola e immuni al drag*

2. ✅ **Risolto (Slice 18)** — **Linee di costruzione**
   Flag `construction` sulle entità: disegnate tratteggiate/colorate diverse, **escluse dai profili** (niente estrusione) ma piene partecipanti a snap e vincoli. Toggle nel tool di disegno o nel pannello per convertire entità esistenti.
   → *implementato: flag su linee/cerchi/archi/curve; tratteggiate in viewport; escluse da find_closed_loops e dai cerchi-profilo; tasto `C` nei 4 tool di disegno + operatore "Costruzione on/off" sulla selezione*

3. ✅ **Risolto (Slice 20)** — **Dividi (Split/Break)**
   Operatore esplicito che spezza una linea (o un arco) nel punto cliccato, creando due entità reali con un punto condiviso — risolve il caso "voglio il punto medio di metà segmento": prima dividi A in A′/A″, poi i loro punti medi esistono. (La matematica c'è già nel trim: è un taglio senza rimozione. I vincoli sull'entità divisa vengono rimossi, come nel trim.)
   → *implementato in core/split.py (linee e archi; cerchi/curve segnalati come non divisibili); operatore modale "Dividi" accanto a "Taglia"; eredita il flag costruzione*

4. **Altre funzionalità CAD da valutare** (in lavorazione, ordine valore/sforzo):
   - ✅ **Fillet/chamfer 2D (Slice 21)** — raccordo (arco tangente) e smusso (segmento) sull'angolo tra due linee
   - ✅ **Simmetria/mirror (Slice 22)** — operazione Specchia (copia speculare) + vincolo Simmetrico (decomposto: addSymmetricLine rotto in py-slvs)
   - ✅ **Revolve (Slice 23)** — solido di rivoluzione attorno a una linea-asse, via modificatore Screw + Empty orientato (angolo/passi parametrici)
   - ✅ **Offset di profilo (Slice 24)** — copia parallela di un loop chiuso di linee a distanza d (solo linee; concavità auto-intersecanti non ripulite)
   - ✅ **Pattern lineari/circolari (Slice 25)** — serie lineare (passo X/Y) e circolare (centro+angolo); duplicazione che conserva il verso
   - ✅ **Export DXF (Slice 26)** — DXF ASCII (LINE/CIRCLE/ARC, curve come segmenti); costruzione su layer CONSTRUCTION

**Punto 4 COMPLETATO** (fillet/chamfer, mirror, revolve, offset, pattern, DXF). Tutto il piano concordato (punti 1-4) è chiuso.
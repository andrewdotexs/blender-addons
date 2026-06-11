# TODO

## Bug (priorità alta)

- Come vedi nell'immagine, ho disegnato un primo segmento, poi, partendo dal suo punto medio, ne ho disegnato un altro. Se provo a disegnare un segmento dalla metà del segmento già diviso non riesco (il segmento in rosso è quello che avrei voluto disegnare) 
![bug001](..\static\images\bug001.png)

- Quando si inserisce un vincolo che comprende un segmento creato a partire dal punto medio di un altro segmento, questo non reta agganciato al punto medio (vedi cerchi in rosso)
![bug002a](..\static\images\bug002a.png)
![bug002b](..\static\images\bug002b.png)

- Quando disegno una linea partendo dal punto medio di un segmento e poi successivamento muovo il vertice, questo non resta agganciato e si muove liberamente.

## Migliorie (priorità media)

- Aggiungere lo snap dei vertici anche quando si spostano tramite la funzione "Muovi punto"

- Visualizzare le quote anche per il cerchio e l'arco quando si seleziona "Raggio"

- Aggiungere le curve come elemento nativo dello sketch

## Nuove funzionalità (**prima di implementarle ragioniamo assieme**) (priorità bassa)

- Aggiungere la gestione parametrica con la possibilità di assegnare lo stesso parametro a più dimensioni della geometria

- Implementare la conversione da scketch a mesh di Blender nativa. Le modifiche fatte sullo sketch dovranno riflettersi sulla mesh nativa. Tutte le operazioni di modifica eseguite sulla mesh nativa, dovranno poter essere modificate (nei loro parametri) e/o cancellate (ritornando alla situazione pre-modifica)
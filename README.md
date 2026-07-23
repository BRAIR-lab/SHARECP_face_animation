# Robot Eyes

Occhi robotici **espressivi e animati proceduralmente** per lo schermo di un
robot (formato **16:9 HD, 1280×720**). Gli occhi sono bianchi su sfondo nero,
grandi e morbidi — uno stile pensato per l'interazione con i bambini (robot tipo
Baymax). Comunicano lo stato emotivo (felice, triste, arrabbiato, stanco,
interessato, eccitato, sorpreso…) e **non** sono immagini pre-renderizzate: ogni
frame viene disegnato da un piccolo insieme di parametri geometrici, così le
transizioni tra emozioni sono **interpolate** e fluide, e il robot appare sempre
"vivo" grazie a micro-movimenti continui.

![Anteprima delle emozioni](docs/preview.png)

## Idea di design

Ispirato allo stato dell'arte per occhi robotici espressivi (Anki **Cozmo /
Vector**, [FluxGarage/RoboEyes](https://github.com/FluxGarage/RoboEyes),
[ggldnl/Procedural-Expression-Library](https://github.com/ggldnl/Procedural-Expression-Library)):

- **Emozione = parametri, non immagini.** Ogni occhio è un rettangolo arrotondato
  bianco; due "palpebre" (maschere nere) su alto e basso, inclinabili e curvabili,
  generano tutte le espressioni.
- **Transizioni interpolate.** Cambiando emozione, tutti i parametri numerici
  vengono interpolati dallo stato attuale al nuovo con easing morbido (S-curve).
- **Aliveness sempre attiva.** Anche mantenendo la stessa emozione ci sono
  battito di ciglia casuale, micro-saccadi dello sguardo e un leggero "respiro".
  L'ampiezza/frequenza scala con l'`energy` dell'emozione (eccitato = vivace,
  stanco = calmo).

## Tre "versioni" (funzioni componibili)

Tutto vive in un'unica libreria; le funzioni extra sono **componibili** e
**disattivate di default**, quindi il comportamento base resta identico. Ogni
funzione ha la sua demo:

| Demo | Cosa mostra | Serve la webcam? |
|------|-------------|------------------|
| `demo.py` | versione base: emozioni + aliveness | no |
| `demo_reactions.py` | emozioni + **reazioni one-shot** | no |
| `demo_face_tracking.py` | **inseguimento del viso** in tempo reale (+ reazioni) | sì |

![Funzioni extra](docs/features.png)

## Installazione

```bash
pip install -r requirements.txt
```

Unica dipendenza di base: `pygame`. Per l'inseguimento del viso serve anche
OpenCV:

```bash
pip install -r requirements-camera.txt
```

## Demo base (per mostrarla ai colleghi)

```bash
py demo.py                 # finestra 1280x720
py demo.py --fullscreen    # a schermo intero, per lo schermo del robot
py demo.py --sample 1      # rendering più leggero (Raspberry Pi)
```

Tasti:

| Tasto | Azione |
|------|--------|
| `1`–`8` | neutral · happy · sad · angry · tired · interested · excited · surprised |
| `SPACE` | emozione casuale |
| `B` | battito di ciglia |
| `F` | schermo intero on/off |
| `H` | mostra/nascondi etichetta |
| `ESC` | esci |

## Stile grafico (appeal)

Lo sfondo resta nero e gli occhi bianchi, ma di default è attivo uno stile
**ENHANCED** che li rende molto più accattivanti — pensato per l'interazione con
i bambini:

- **glow / bloom**: alone luminoso morbido → gli occhi sembrano *emissivi* (come
  un vero schermo/LED) invece di ritagli piatti;
- **gradiente freddo** nel riempimento (bianco → azzurrino leggerissimo) → dà
  profondità;
- **catchlight glossy**: riflessi bianchi brillanti → l'elemento che rende gli
  occhi "vivi" e teneri;
- il glow **pulsa** dolcemente col respiro e i riflessi hanno una leggera
  parallasse rispetto allo sguardo.

![FLAT vs ENHANCED](docs/style.png)

### Colore in funzione dell'emozione

Ogni emozione ha una sua **palette** (colore del glow + guadagno di luminosità +
tinta sottile del riempimento): happy caldo dorato, angry rosso caldo, sad blu
freddo e più spento, excited ciano brillante, tired grigio smorzato, neutro
bianco-freddo. Le palette sono **parametri interpolati**, quindi cambiando umore
**cambia gradualmente anche il colore** (es. neutro → arrabbiato si scalda).

Il livello di colore è globale e regolabile con `color_accent` (0 = tutto neutro
bianco-freddo, 1 = accento pieno):

```python
from robot_eyes import RobotEyes, ENHANCED, FLAT, EyeStyle, EmotionPalette, RGB

RobotEyes(style=ENHANCED)                              # default (accento 0.85)
RobotEyes(style=EyeStyle(color_accent=0.4))            # colori più tenui/neutri
RobotEyes(style=EyeStyle(glow_strength=1.4))           # glow più intenso
RobotEyes(style=EyeStyle(color_accent=0.0))            # monocromatico bianco-freddo
RobotEyes(style=FLAT)                                  # nessun effetto (Pi)
```

Per personalizzare il colore di una singola emozione, modifica la sua `palette`
in [`robot_eyes/emotions.py`](robot_eyes/emotions.py) (usa `_pal(...)`), oppure a
runtime `EMOTIONS["angry"].palette = EmotionPalette(glow=RGB(230,70,50), ...)`.

Nelle demo: flag `--flat`, e in `demo.py` il tasto `G` alterna enhanced/flat a
runtime. Su Raspberry Pi, se il glow pesa, usa `--flat` e/o `--sample 1`.

## Reazioni one-shot

Le reazioni sono brevi animazioni che si sovrappongono all'emozione corrente e
poi svaniscono, **senza** cambiare lo stato emotivo (diversamente da
un'emozione, che è uno stato persistente raggiunto per interpolazione).

```bash
py demo_reactions.py
```

Disponibili: `wink`, `blink`, `confused`, `laugh`, `nod`, `shake`,
`look_around`, `pop` (a runtime: `eyes.available_reactions`). Dal codice:

```python
eyes.play("wink")      # strizza l'occhio destro
eyes.play("laugh")     # rimbalzo allegro
```

## Inseguimento del viso (webcam)

```bash
pip install -r requirements-camera.txt
py demo_face_tracking.py                 # camera 0
py demo_face_tracking.py --camera 1
py demo_face_tracking.py --fullscreen --sample 1   # schermo robot / Pi
```

Rileva il volto con il classificatore Haar di OpenCV (nessun modello da
scaricare, leggero, gira su Raspberry Pi). Il rilevamento gira in un **thread
separato** su un frame ridotto, così il rendering a 60 fps non si blocca mai.

In basso a destra viene mostrata un'**anteprima live della camera con il
bounding box** del viso rilevato (tasto `P` per mostrare/nascondere, oppure
`--no-preview`). L'overlay è disegnato in pygame, quindi non serve OpenCV con
GUI.

Comportamento (**l'emozione non cambia da sola**, cambia solo lo sguardo):

- **viso in camera** → gli occhi si spostano un po' a destra / sinistra / al
  centro seguendo la posizione della persona nel frame, mantenendo l'emozione
  corrente;
- **nessun viso** → il robot **si guarda attorno** (scansione ampia) finché non
  ritrova qualcuno.

Dal codice l'integrazione è due righe:

```python
from robot_eyes import RobotEyes, FaceTracker

eyes = RobotEyes(emotion="neutral")   # scegli tu l'emozione da mantenere
tracker = FaceTracker(); tracker.start()
# nel loop:
obs = tracker.latest()
eyes.look_at(obs.nx, obs.ny) if obs else eyes.search()
```

Le tre modalità di sguardo (`eyes.gaze_mode`):

| Metodo | Modalità | Effetto |
|--------|----------|---------|
| `eyes.look_at(nx, ny)` | `follow` | segue un punto normalizzato in `[-1,1]` (`(0,0)` = dritto davanti) |
| `eyes.search()` | `search` | scansione ampia e deliberata (cerca qualcuno) |
| `eyes.look_forward()` | `idle` | micro-saccadi sottili di default |

`look_at` è pilotabile da **qualsiasi** sorgente, non solo OpenCV (un altro
tracker, un sensore, il mouse…). L'emozione resta sempre sotto il tuo controllo
via `set_emotion`.

#### Scegliere la camera / Intel RealSense D435i

Se hai più camere (o una **RealSense D435i**), individua l'indice giusto:

```bash
py demo_face_tracking.py --list-cameras
```

Stampa gli indici che si aprono con risoluzione e canali. La RealSense **RGB** è
esposta come normale camera UVC a colori (3 canali) — scegli quel nodo, non il
nodo *Depth* (che non si apre come colore e viene ignorato). Poi:

```bash
py demo_face_tracking.py --camera 2                 # indice della RealSense RGB
py demo_face_tracking.py --camera 2 --camera-size 640x480
py demo_face_tracking.py --camera 2 --backend dshow # se l'auto (MSMF) fa i capricci
```

Opzioni utili di `FaceTracker`: `backend` (`"dshow"`/`"msmf"`/`"v4l2"`/auto),
`capture_size=(w, h)`. La preview in basso a destra ti fa riconoscere subito
quale camera fisica stai usando. *(Verificato: la D435i RGB apre e trasmette
frame a colori tramite OpenCV come una qualsiasi UVC.)*

## Gesti e finestra

- **Finestra ridimensionabile**: trascina i bordi → gli occhi si riscalano
  automaticamente. Tasto `F` (o `--fullscreen`) per lo schermo intero, che si
  adatta da solo al display: usa `FULLSCREEN | SCALED`, cioè mantiene la
  risoluzione logica 16:9 e lascia scalare la GPU (rapporto d'aspetto
  preservato; eventuali bande sono invisibili perché lo sfondo è nero). Se il
  driver non supporta `SCALED`, ripiega sul fullscreen nativo alla risoluzione
  reale del desktop.
- **Quadruplo tap / click** sullo schermo → la faccia diventa **divertita**
  (`amused`, con **occhi un po' più grandi**) per **~2 secondi**, poi torna da
  sola all'emozione precedente. Funziona sia col mouse sia col touch (eventi
  `FINGERDOWN`). Personalizzabile:

  ```python
  eyes.configure_tap(taps=3, within=1.5, emotion="amused", hold=2.0)
  # e nel tuo loop, ad ogni tocco:  eyes.tap()   (o eyes.handle_event(event))
  ```

## Audio

Il robot ha una piccola "voce" sintetizzata a runtime (nessun file audio
esterno). I suoni sono associati alle emozioni, suonano **al cambio di
emozione** e **ogni tanto** se l'emozione resta stabile (versione idle più
tenue). Due **set audio** selezionabili:

- **`chirp`** (default): beep/trilli robotici (stile R2-D2 / Cozmo) — happy
  sale, sad scende, angry ronza, excited trilla…
- **`voice`**: vocalizzi **più naturali/umani** (sintesi a formanti: vocali +
  respiro) — piccoli "a-ha", sospiri, sbadigli, risatine "he-he", "hm?", "oh!".
  Più adatto all'interazione con i bambini.

```python
RobotEyes(sound_pack="voice")   # oppure "chirp" (default)
eyes.set_sound_pack("voice"); eyes.toggle_sound_pack()
```

Nelle demo: flag `--voice`, tasto `V` per alternare i due set a runtime.

Ascolta/scegli i suoni senza avviare la demo (esporta tutti i WAV):

```bash
py tools/export_sounds.py        # scrive sounds_preview/<pack>/<emozione>.wav
```

- Attivo di default; `RobotEyes(audio=False)` o flag `--mute` per partire muto;
  tasto `M` nelle demo per mutare/smutare a runtime.
- Volume: `RobotEyes(volume=0.5)` o `eyes.set_volume(0.3)`.
- Si **disattiva da solo** senza errori se non c'è una scheda audio.
- Usa solo `pygame.mixer` + stdlib (niente dipendenze o file aggiuntivi).

## Uso come libreria (API)

Questa è l'integrazione tipica sul robot: un altro componente decide lo stato
emotivo e chiama `set_emotion`.

```python
from robot_eyes import RobotEyes

eyes = RobotEyes(size=(1280, 720))   # apre la finestra
eyes.set_emotion("happy")            # transizione morbida (default 0.6 s)
eyes.run()                           # loop bloccante a 60 fps
```

Se hai già il tuo loop (o vuoi integrarti con il resto del robot):

```python
import pygame
from robot_eyes import RobotEyes

eyes = RobotEyes(size=(1280, 720))
clock = pygame.time.Clock()
while running:
    dt = clock.tick(60) / 1000
    eyes.update(dt)      # avanza transizione + aliveness
    eyes.render()        # disegna sullo schermo
    pygame.display.flip()

# in qualunque momento, da qualunque parte del codice:
eyes.set_emotion("excited", duration=0.4)
```

Vedi [`examples/api_usage.py`](examples/api_usage.py) per un esempio completo.

### Emozioni disponibili

`neutral`, `happy`, `sad`, `angry`, `tired`, `interested`, `excited`,
`surprised` (elenco a runtime: `eyes.available_emotions`).

## Aggiungere o modificare emozioni

Le emozioni sono preset in [`robot_eyes/emotions.py`](robot_eyes/emotions.py).
Basta aggiungere una voce al dizionario `EMOTIONS` con i parametri geometrici —
nessuna immagine da disegnare. I parametri principali (vedi docstring nel file):

- `width`, `height`, `radius` — dimensione e arrotondamento dell'occhio;
- `upper_lid_inner/outer`, `lower_lid_inner/outer` — quanto le palpebre alta/bassa
  coprono l'occhio ai lati interno/esterno (le differenze creano l'inclinazione);
- `upper_curve`, `lower_curve` — curvatura delle palpebre (es. il sorriso felice);
- `spacing`, `offset_y` — distanza fra gli occhi e posizione verticale;
- `energy` — quanto è "vivace" l'aliveness in quello stato.

## Anteprima senza schermo

Per rigenerare la griglia di anteprima (`docs/preview.png`) in modalità headless
(utile via SSH / CI, non serve un display):

```bash
py tools/render_sheet.py docs/preview.png
```

## Struttura

```
robot_eyes/
  emotions.py       # parametri degli occhi + preset delle emozioni
  interpolation.py  # easing e interpolazione dei parametri
  aliveness.py      # battito ciglia, saccadi, respiro, sguardo
  reactions.py      # reazioni one-shot (wink, laugh, ...)
  audio.py          # suoni per emozione: pack "chirp" e "voice" (sintesi)
  vision.py         # FaceTracker (OpenCV) per l'inseguimento del viso
  preview.py        # overlay camera + bounding box (pygame)
  style.py          # stile grafico: glow, gradiente, catchlight (ENHANCED/FLAT)
  renderer.py       # disegno pygame degli occhi
  eyes.py           # classe RobotEyes (API pubblica)
  config.py         # costanti (risoluzione, colori, fps)
demo.py                   # base: emozioni + aliveness
demo_reactions.py         # + reazioni one-shot
demo_face_tracking.py     # + inseguimento del viso (webcam)
examples/api_usage.py
tools/render_sheet.py     # anteprima emozioni headless -> PNG
tools/export_sounds.py    # esporta tutti i suoni in WAV
requirements.txt          # pygame
requirements-camera.txt   # opencv (solo per il face tracking)
```

## Note per il deploy su Raspberry Pi

- Usa `--sample 1` (o `RobotEyes(supersample=1)`) per dimezzare il costo di
  rendering; a `supersample=2` i bordi curvi sono più lisci ma si disegna a 2×.
- Se il glow pesa troppo, usa lo stile `--flat` (`RobotEyes(style=FLAT)`): niente
  bloom/gradiente, rendering minimo.
- Il codice è puro Python + pygame, senza numpy né altre dipendenze pesanti.
- Per avvio a schermo intero all'accensione del robot: `py demo.py --fullscreen`.
```

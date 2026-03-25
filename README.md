# Drone Control System — MK_I

Sistema di controllo a terra per drone custom con streaming video live, telemetria in tempo reale e tuning PID via TCP/IP.

> Sviluppato da **Davide Placidi** & **Kenneth John Miravalles Gomez** — 2025

---

## Struttura del progetto

```
drone_test/
├── GroundStation_qt.py     # Ground station  (PyQt6)
├── pidtuning_qt.py         # PID tuning software  (PyQt6)
├── GroundStation.py        # Ground station  (CustomTkinter — legacy)
├── pidtuning.py            # PID tuning software  (CustomTkinter — legacy)
├── pidtuning_rasp.py       # Firmware Raspberry Pi — solo PID
├── raspberry_sim.py        # Simulatore Raspberry Pi con face tracking
├── sensore.py              # Filtro Kalman e media mobile per sensori
├── colore.py               # Rilevamento colori via OpenCV
├── grafico.py              # Stub matplotlib
├── icons/
│   ├── drone.ico
│   ├── takeoff.png
│   ├── OFF.png
│   ├── up.png
│   ├── down.png
│   ├── tracking.png
│   └── delete.png
└── README.md
```

---

## Architettura di sistema

```
┌──────────────────────────────────────────────────────┐
│                  GROUND STATION  (PC)                │
│                                                      │
│  GroundStation_qt.py                                 │
│  ├─ TCP Server :9999  ←  video stream (JPEG)         │
│  ├─ TCP Server :9998  ←  telemetria  (pickle)        │
│  └─ TCP Server :9997  →  comandi     (UTF-8)         │
│                                                      │
│  pidtuning_qt.py                                     │
│  ├─ TCP Server :9998  ←  roll / pitch / PID          │
│  └─ TCP Server :9997  →  SET_P / SET_I / SET_D       │
└─────────────────────┬────────────────────────────────┘
                      │  TCP  (Wi-Fi / Hotspot)
┌─────────────────────▼────────────────────────────────┐
│              RASPBERRY PI  (sul drone)               │
│  pidtuning_rasp.py  /  raspberry_sim.py              │
│  ├─ PiCamera2  →  JPEG stream                        │
│  ├─ Serial  /dev/ttyACM0  @  115200 baud             │
│  └─ Face tracking  (Haar cascade OpenCV)             │
└─────────────────────┬────────────────────────────────┘
                      │  UART seriale
┌─────────────────────▼────────────────────────────────┐
│           MICROCONTROLLER  (Arduino / STM32)         │
│  ├─ Controllo motori PWM                             │
│  ├─ Lettura IMU  (roll, pitch)                       │
│  └─ Loop PID                                         │
└──────────────────────────────────────────────────────┘
```

---

## Ground Station — `GroundStation_qt.py`

Interfaccia principale di monitoraggio e controllo del drone.

```
┌─ GROUNDSTATION | MK_I ──────────────────── [—] [✕] ─┐
│ ● VIDEO :9999   ● DATA :9998   ● CMD :9997   MK_I v1.0│
├──────────────────────────────────────────────────────┤
│  ┌─ LIVE FEED ──────────────┐  ┌─ 3D ATTITUDE ──────┐│
│  │                          │  │   [drone 3D view]  ││
│  │   video stream 520×295   │  │                    ││
│  │                          │  │  ┌────┐┌────┐┌────┐││
│  └──────────────────────────┘  │  │ROLL││PTCH││THR │││
│                                │  └────┘└────┘└────┘││
│                                └────────────────────┘│
├──────────────────────────────────────────────────────┤
│  [TAKEOFF]  [TRACKING MODE]  [↑]  [↓]  [OFF]        │
└──────────────────────────────────────────────────────┘
```

| Sezione | Dettaglio |
|---|---|
| **Status bar** | Indicatori `●` per VIDEO · DATA · CMD — rosso = in attesa, verde = connesso |
| **Live Feed** | Stream JPEG scalato a 520×295, aggiornato a ~25 fps |
| **3D Attitude** | Modello drone che ruota in real-time su roll/pitch — 50 ms refresh |
| **Metric cards** | ROLL · PITCH · THROTTLE con valore grande in font monospace |
| **Comando bar** | TAKEOFF · TRACKING MODE · ↑ · ↓ · OFF |
| **Titlebar** | Draggabile, pulsanti minimize `—` e close `✕` |

### Porte TCP

| Porta | Flusso | Payload |
|---|---|---|
| `9999` | ← Raspberry Pi | Frame JPEG — header 4 byte big-endian + dati |
| `9998` | ← Raspberry Pi | `pickle.dumps({"roll":…, "pitch":…, "throttle":…})` + header 4 byte |
| `9997` | → Raspberry Pi | Stringa UTF-8 es. `"TAKEOFF"` |

---

## PID Tuning Software — `pidtuning_qt.py`

Strumento per ottimizzare i guadagni PID in volo.

```
┌─ PID TUNING SOFTWARE ───────────────────── [—] [✕] ─┐
│ ● DATA :9998   ● CMD :9997                  MK_I v1.0│
├──────────────────────────────────────────────────────┤
│  ┌─ 3D ATTITUDE ────────────┐  ┌─ FLIGHT DATA ──────┐│
│  │                          │  │  ┌────────┐┌──────┐││
│  │   [drone 3D view]        │  │  │ PITCH  ││ ROLL │││
│  │                          │  │  │  0.0°  ││ 0.0° │││
│  │                          │  │  └────────┘└──────┘││
│  │                          │  │  ── PID GAINS ─────││
│  │                          │  │  ┌──┐ ┌──┐ ┌──┐   ││
│  └──────────────────────────┘  │  │P ││I ││D │   ││
│                                │  └──┘ └──┘ └──┘   ││
│                                └────────────────────┘│
├──────────────────────────────────────────────────────┤
│  [MOSTRA GRAFICO]  [TAKEOFF]  [OFF]  [SET NEW PID]   │
├──────────────────────────────────────────────────────┤
│  SET GAINS ─── P [_______][INVIA]  I [___][INVIA]   │
│                D [_______][INVIA]                    │
└──────────────────────────────────────────────────────┘
```

| Sezione | Dettaglio |
|---|---|
| **Status bar** | Indicatori `●` per DATA · CMD |
| **3D Attitude** | Drone 3D isometrico (elev=26°, azim=45°), refresh 50 ms |
| **Flight Data** | Metric cards PITCH · ROLL aggiornate via segnale Qt |
| **PID Gains** | Metric cards P · I · D con 3 decimali |
| **Mostra Grafico** | Plot matplotlib roll/pitch vs tempo — svuota log alla chiusura |
| **SET GAINS** | Campi P / I / D con invio via `SET_P 0.xxxx` |

### Porte TCP

| Porta | Flusso | Payload |
|---|---|---|
| `9998` | ← Raspberry Pi | `pickle.dumps({"roll":…,"pitch":…,"P":…,"I":…,"D":…})` |
| `9997` | → Raspberry Pi | `"SET_P 0.1234"` · `"SET_I …"` · `"SET_D …"` · `"TAKEOFF"` · `"OFF"` |

---

## Firmware Raspberry Pi

### `pidtuning_rasp.py`
Sessioni di tuning PID senza camera.

- Legge **20 byte** dalla seriale MCU: `[roll, pitch, P, I, D]` — 5 × `float32`
- Scrive **9 byte** alla seriale MCU: `[0xAA, mode, P, I, D]`
- Mapping mode: `OFF=0` · `TAKEOFF=1` · `SETTING=2`

### `raspberry_sim.py`
Simulatore completo per sviluppo desktop (sostituisce il Raspberry Pi).

- Streaming JPEG da webcam con face tracking Haar cascade
- Calcolo yaw: `yaw = (delta_x / 320) × 45°` — clampato a ±45°
- Comandi `PLUS` / `MINUS` per regolare il throttle
- Legge **12 byte** dalla seriale: `[roll, pitch, throttle]` — 3 × `float32`

---

## Installazione

```bash
pip install PyQt6 matplotlib numpy opencv-python scipy Pillow
```

> Versioni **legacy** (CustomTkinter):
> ```bash
> pip install customtkinter
> ```

---

## Avvio

> **Regola generale:** avviare sempre il software sul **PC prima** del firmware sul Raspberry Pi — il PC fa da server TCP e aspetta la connessione in ingresso.

### Ground Station
```bash
python GroundStation_qt.py
```

### PID Tuning
```bash
python pidtuning_qt.py
```

### Firmware Raspberry Pi
```bash
# Imposta l'IP del PC nelle prime righe del file scelto
python pidtuning_rasp.py    # solo tuning PID
python raspberry_sim.py     # simulatore completo con video
```

---

## Protocollo dati

### Telemetria (downlink)
```
MCU  →[UART 115200]→  Raspberry Pi  →[TCP pickle]→  Ground Station
```

Dizionario pickle inviato dal Raspberry:
```python
{
    "roll":     float,   # gradi  — GroundStation + PID tuning
    "pitch":    float,   # gradi  — GroundStation + PID tuning
    "throttle": float,   # μs     — solo GroundStation
    "P":        float,   #         solo PID tuning
    "I":        float,
    "D":        float,
}
```

### Comandi (uplink)
```
Ground Station  →[TCP UTF-8]→  Raspberry Pi  →[UART struct]→  MCU
```

| Comando | Descrizione |
|---|---|
| `TAKEOFF` | Avvia il volo |
| `OFF` | Spegni motori |
| `TRACKING` | Attiva face tracking |
| `PLUS` | Aumenta throttle |
| `MINUS` | Diminuisci throttle |
| `SETTING` | Entra in modalità impostazione PID |
| `SET_P 0.1234` | Imposta guadagno proporzionale |
| `SET_I 0.0050` | Imposta guadagno integrale |
| `SET_D 0.0012` | Imposta guadagno derivativo |

---

## Note tecniche

| Aspetto | Dettaglio |
|---|---|
| **Thread TCP** | Gira come `daemon` — non blocca la chiusura dell'app |
| **Thread-safety GUI** | `pyqtSignal` garantisce aggiornamenti cross-thread sicuri |
| **Timer refresh** | 40 ms GUI · 50 ms drone canvas |
| **Drone canvas** | `draw_idle()` invece di `draw()` — non blocca il main thread |
| **Finestra** | `FramelessWindowHint` — titlebar custom draggabile |
| **Status dots** | Emessi da `NetworkWorker` al momento della connessione/disconnessione |
| **Flight log** | Accumulato in `NetworkWorker` con lock — svuotato alla chiusura del plot |

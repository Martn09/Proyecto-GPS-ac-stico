"""
emisor_tono.py
--------------
Genera y reproduce por el parlante del computador un tono puro continuo
a una frecuencia fija. Es la señal que el receptor (ESP32 + INMP441) va
a grabar; "receptor_distancia.py" la detecta y la usa para estimar la
distancia parlante-micrófono en tiempo real a partir de su FASE.

Ejecutar simplemente:
    python emision/emisor_tono.py

y dejarlo corriendo (Ctrl+C para detener) mientras corre, en otra
terminal, python recepcion/receptor_distancia.py.

IMPORTANTE: la frecuencia FRECUENCIA_HZ debe ser EXACTAMENTE la misma
en este script y en receptor_distancia.py.
"""

import sys
import numpy as np
import sounddevice as sd

# ---------- Parámetros (deben coincidir con receptor_distancia.py) ----------
FRECUENCIA_HZ = 4000.0   # tono audible, dentro de la respuesta típica de
                          # parlantes de PC y del INMP441; lo bastante alto
                          # para alejarse del ruido ambiente de baja frecuencia
FS = 44100                # frecuencia de muestreo de reproducción
AMPLITUD = 0.6             # 0..1, deja margen para no saturar el parlante
BLOQUE = 1024               # tamaño de bloque del callback de audio


def main():
    fase = 0.0
    incremento = 2 * np.pi * FRECUENCIA_HZ / FS

    def callback(outdata, frames, time_info, status):
        nonlocal fase
        if status:
            print(status, file=sys.stderr)
        t = fase + incremento * np.arange(frames)
        outdata[:, 0] = AMPLITUD * np.sin(t)
        # se mantiene la fase acumulada para que el tono sea continuo
        # entre un bloque de audio y el siguiente (sin "clics")
        fase = (t[-1] + incremento) % (2 * np.pi)

    print(f"Reproduciendo tono continuo de {FRECUENCIA_HZ:.1f} Hz "
          f"(fs={FS} Hz). Ctrl+C para detener.")
    try:
        with sd.OutputStream(channels=1, samplerate=FS, blocksize=BLOQUE,
                              callback=callback):
            while True:
                sd.sleep(1000)
    except KeyboardInterrupt:
        print("\nDetenido.")


if __name__ == "__main__":
    main()

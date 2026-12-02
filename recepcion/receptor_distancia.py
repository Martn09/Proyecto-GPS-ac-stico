"""
receptor_distancia.py
----------------------
Lee el stream binario que envía el ESP32 (receptor_i2s.ino) por USB,
detecta el tono continuo generado por emisor_tono.py mediante
demodulación I/Q, y a partir de la FASE de ese tono calcula la
distancia parlante-micrófono EN TIEMPO REAL, graficándola.

Método (importante entender qué mide esto):

    No hay reloj compartido entre el computador que reproduce el tono
    y el ESP32 que lo graba, así que no se puede medir un tiempo de
    vuelo absoluto con un solo tono continuo (eso vendrá más adelante
    en el proyecto, con pulsos/chirps y detección de instantes de
    llegada). Lo que SÍ se puede medir sin sincronizar relojes es el
    CAMBIO de distancia: si la distancia cambia, la fase del tono
    recibido cambia proporcionalmente (es el mismo principio del
    desplazamiento Doppler). Por eso este script:

      1. Pide al usuario la distancia inicial medida (calibración).
      2. Sigue la fase del tono de forma continua.
      3. Convierte cada cambio de fase en un cambio de distancia:
             delta_d = -(delta_fase) * velocidad_sonido / (2*pi*f0)
      4. Grafica  distancia_inicial + delta_d  en tiempo real.

    Si al mover el parlante la distancia se mueve en el sentido
    contrario al esperado, cambia el signo de SIGNO_DISTANCIA más
    abajo.

Al terminar la sesión (se cierra la ventana de la gráfica o Ctrl+C),
se guarda todo en una carpeta nueva con fecha y hora, dentro de
--carpeta (por defecto, la carpeta "grabaciones/" en la raíz del proyecto):

    crudo.wav       forma de onda cruda tal como la entrega el
                    micrófono (sin filtrar), lista para abrir con
                    cualquier reproductor o para reprocesar después.
    distancia.csv   t_s, distancia_m calculados en esta sesión.
    metadata.json   condiciones de la grabación (fecha, parámetros,
                    distancia inicial, temperatura, bloques perdidos).

Requiere: pyserial, numpy, scipy, matplotlib
    pip install pyserial numpy scipy matplotlib
"""

import sys
import os
import wave
import csv
import json
import struct
import threading
import queue
import argparse
from datetime import datetime

import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi
import matplotlib.pyplot as plt
import matplotlib.animation as animation

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("Falta pyserial: pip install pyserial")
    sys.exit(1)

# ---------- Parámetros que deben coincidir con el firmware y el emisor ----------
FRECUENCIA_HZ = 4000.0     # debe ser igual a emisor_tono.py
SAMPLE_RATE = 32000        # debe ser igual a SAMPLE_RATE en receptor_i2s.ino
N_MUESTRAS = 256           # debe ser igual a N_MUESTRAS en receptor_i2s.ino
BAUD = 921600

SIGNO_DISTANCIA = +1.0     # cambiar a -1.0 si el sentido sale invertido
CORTE_PASABAJOS_HZ = 80.0  # ancho de banda para seguir la fase (Hz)
UMBRAL_AMPLITUD = 40.0     # nivel mínimo (cuentas int16) para considerar
                           # que el tono SÍ se está recibiendo
VENTANA_GRAFICA_S = 20.0   # segundos visibles en la gráfica

HEADER_FMT = "<IIH"        # seq (u32), t_us (u32), n (u16)
HEADER_LEN = struct.calcsize(HEADER_FMT)
DIRECTORIO_PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ---------------------------------------------------------------------------
# Lectura del puerto serie en un hilo aparte: reensambla el protocolo binario
# definido en receptor_i2s.ino y entrega bloques de muestras ya validados.
# ---------------------------------------------------------------------------
class LectorSerial(threading.Thread):
    def __init__(self, puerto, baud, salida_q):
        super().__init__(daemon=True)
        self.ser = serial.Serial(puerto, baud, timeout=1)
        self.salida_q = salida_q
        self._detener = threading.Event()
        self.bloques_perdidos = 0
        self.ultimo_seq = None

    def run(self):
        buf = bytearray()
        while not self._detener.is_set():
            chunk = self.ser.read(4096)
            if chunk:
                buf.extend(chunk)
            # busca el byte de sincronismo y trata de extraer bloques completos
            while True:
                idx = buf.find(b"\xAA")
                if idx < 0:
                    buf.clear()
                    break
                if idx > 0:
                    del buf[:idx]
                if len(buf) < 1 + HEADER_LEN:
                    break
                seq, t_us, n = struct.unpack(HEADER_FMT, buf[1:1 + HEADER_LEN])
                total = 1 + HEADER_LEN + n * 2 + 1
                if len(buf) < total:
                    break
                payload = buf[1:total - 1]
                chk_recibido = buf[total - 1]
                chk = 0
                for b in payload:
                    chk ^= b
                if chk != chk_recibido:
                    # bloque corrupto: se descarta solo el byte de
                    # sincronismo para reintentar resincronizar
                    del buf[0:1]
                    continue
                muestras = np.frombuffer(
                    bytes(buf[1 + HEADER_LEN:total - 1]), dtype="<i2"
                )
                del buf[:total]

                if self.ultimo_seq is not None and seq != self.ultimo_seq + 1:
                    self.bloques_perdidos += max(0, seq - self.ultimo_seq - 1)
                self.ultimo_seq = seq

                self.salida_q.put((seq, t_us, muestras))

    def detener(self):
        self._detener.set()
        try:
            self.ser.close()
        except Exception:
            pass


def elegir_puerto(puerto_arg):
    if puerto_arg:
        return puerto_arg
    puertos = list(list_ports.comports())
    if not puertos:
        print("No se encontró ningún puerto serie. Conecta el ESP32 y "
              "usa --puerto para indicarlo manualmente.")
        sys.exit(1)
    if len(puertos) == 1:
        return puertos[0].device
    print("Puertos disponibles:")
    for p in puertos:
        print(f"  {p.device}  ({p.description})")
    print("Indica uno con --puerto COMx  (o /dev/ttyUSB0 en Linux/Mac)")
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--puerto", default=None, help="Puerto serie del ESP32")
    parser.add_argument("--distancia0", type=float, default=None,
                         help="Distancia inicial medida, en metros")
    parser.add_argument("--temperatura", type=float, default=None,
                         help="Temperatura ambiente, en °C")
    parser.add_argument(
        "--carpeta",
        default=os.path.join(DIRECTORIO_PROYECTO, "grabaciones"),
        help="Carpeta donde se guardan las sesiones (por defecto, "
             "grabaciones/ en la raíz del proyecto)",
    )
    parser.add_argument("--nombre", default=None,
                         help="Etiqueta opcional para el nombre de la sesión")
    args = parser.parse_args()

    distancia0 = args.distancia0
    if distancia0 is None:
        distancia0 = float(input("Distancia inicial parlante-micrófono (m): "))
    temperatura = args.temperatura
    if temperatura is None:
        t_in = input("Temperatura ambiente en °C [20]: ").strip()
        temperatura = float(t_in) if t_in else 20.0

    # velocidad del sonido en aire, aproximación estándar
    velocidad_sonido = 331.3 * np.sqrt(1.0 + temperatura / 273.15)
    print(f"Velocidad del sonido estimada: {velocidad_sonido:.2f} m/s")

    puerto = elegir_puerto(args.puerto)
    print(f"Abriendo {puerto} a {BAUD} baudios...")

    # ---------------- Archivos de salida de esta sesión ----------------
    fecha_sesion = datetime.now()
    etiqueta = f"_{args.nombre}" if args.nombre else ""
    carpeta_sesion = os.path.join(
        args.carpeta, fecha_sesion.strftime("%Y%m%d_%H%M%S") + etiqueta
    )
    os.makedirs(carpeta_sesion, exist_ok=True)
    ruta_wav = os.path.join(carpeta_sesion, "crudo.wav")
    ruta_csv = os.path.join(carpeta_sesion, "distancia.csv")
    ruta_meta = os.path.join(carpeta_sesion, "metadata.json")

    wav_writer = wave.open(ruta_wav, "wb")
    wav_writer.setnchannels(1)
    wav_writer.setsampwidth(2)
    wav_writer.setframerate(SAMPLE_RATE)

    csv_file = open(ruta_csv, "w", newline="")
    csv_writer = csv.writer(csv_file)
    csv_writer.writerow(["t_s", "distancia_m"])

    q = queue.Queue()
    lector = LectorSerial(puerto, BAUD, q)
    lector.start()

    # ---------------- Estado del demodulador I/Q (continuo entre bloques) ----------------
    total_muestras = 0          # cuenta global de muestras, para la fase del oscilador local
    sos = butter(4, CORTE_PASABAJOS_HZ / (SAMPLE_RATE / 2), btype="low", output="sos")
    zi_i = sosfilt_zi(sos)
    zi_q = sosfilt_zi(sos)

    fase_prev = None            # última fase (sin desenrollar) del bloque anterior
    fase_acumulada = 0.0        # fase totalmente desenrollada, acumulada
    fase_ref = None             # fase acumulada en el instante de calibración

    t_hist = []
    d_hist = []
    t0_abs = None

    # ---------------- Gráfica en tiempo real ----------------
    fig, ax = plt.subplots()
    linea, = ax.plot([], [], "-")
    ax.set_xlabel("Tiempo (s)")
    ax.set_ylabel("Distancia parlante-micrófono (m)")
    ax.set_title(f"Distancia en tiempo real (tono continuo a {FRECUENCIA_HZ:.0f} Hz)")
    ax.grid(True)

    def procesar_bloque(muestras):
        nonlocal total_muestras, zi_i, zi_q, fase_prev, fase_acumulada, fase_ref, t0_abs

        # datos crudos: tal como los entrega el micrófono, sin filtrar
        wav_writer.writeframes(muestras.astype("<i2").tobytes())

        n = len(muestras)
        idx = np.arange(total_muestras, total_muestras + n)
        total_muestras += n

        fase_lo = 2 * np.pi * FRECUENCIA_HZ / SAMPLE_RATE * idx
        x = muestras.astype(np.float64)
        i_raw = x * np.cos(fase_lo)
        q_raw = -x * np.sin(fase_lo)

        i_filt, zi_i = sosfilt(sos, i_raw, zi=zi_i)
        q_filt, zi_q = sosfilt(sos, q_raw, zi=zi_q)

        amplitud = np.hypot(i_filt, q_filt)
        fase = np.arctan2(q_filt, i_filt)

        if fase_prev is None:
            fase_desenrollada = np.unwrap(fase)
        else:
            fase_desenrollada = np.unwrap(np.concatenate(([fase_prev], fase)))[1:]
        fase_prev = fase[-1]

        # acumula el desenrollado de forma continua entre bloques
        if len(fase_desenrollada) > 0:
            offset = fase_acumulada - fase_desenrollada[0]
            fase_desenrollada = fase_desenrollada + offset
            fase_acumulada = fase_desenrollada[-1]

        if fase_ref is None:
            fase_ref = fase_desenrollada[0]
            t0_abs = total_muestras - n  # referencia de tiempo en muestras

        delta_fase = fase_desenrollada - fase_ref
        delta_d = SIGNO_DISTANCIA * (-delta_fase) * velocidad_sonido / (2 * np.pi * FRECUENCIA_HZ)
        distancia = distancia0 + delta_d

        # cuando no hay señal suficiente, no se confía en la fase
        distancia = np.where(amplitud > UMBRAL_AMPLITUD, distancia, np.nan)

        t = (idx - t0_abs) / SAMPLE_RATE
        return t, distancia

    def actualizar(_frame):
        hubo_datos = False
        while True:
            try:
                _, _, muestras = q.get_nowait()
            except queue.Empty:
                break
            hubo_datos = True
            t, distancia = procesar_bloque(muestras)
            # se reduce la cantidad de puntos graficados y guardados (no
            # hace falta dibujar ni registrar las 32000 muestras/segundo)
            paso = 32
            t_ds = t[::paso]
            d_ds = distancia[::paso]
            t_hist.extend(t_ds.tolist())
            d_hist.extend(d_ds.tolist())
            csv_writer.writerows(
                (f"{tt:.5f}", "" if np.isnan(dd) else f"{dd:.5f}")
                for tt, dd in zip(t_ds, d_ds)
            )

        if not hubo_datos:
            return linea,

        t_max = t_hist[-1]
        t_min = max(0.0, t_max - VENTANA_GRAFICA_S)
        while t_hist and t_hist[0] < t_min:
            t_hist.pop(0)
            d_hist.pop(0)

        linea.set_data(t_hist, d_hist)
        ax.set_xlim(t_min, max(t_min + 1.0, t_max))
        validos = [d for d in d_hist if not np.isnan(d)]
        if validos:
            centro = validos[-1]
            ax.set_ylim(centro - 1.0, centro + 1.0)
        return linea,

    ani = animation.FuncAnimation(fig, actualizar, interval=100, blit=False)
    try:
        plt.show()
    finally:
        lector.detener()
        try:
            wav_writer.close()
        except Exception:
            pass
        try:
            csv_file.close()
        except Exception:
            pass

        metadata = {
            "fecha_hora_inicio": fecha_sesion.isoformat(),
            "puerto_serie": puerto,
            "frecuencia_tono_hz": FRECUENCIA_HZ,
            "frecuencia_muestreo_hz": SAMPLE_RATE,
            "muestras_por_bloque": N_MUESTRAS,
            "baudios": BAUD,
            "distancia_inicial_m": distancia0,
            "temperatura_c": temperatura,
            "velocidad_sonido_m_s": velocidad_sonido,
            "signo_distancia": SIGNO_DISTANCIA,
            "corte_pasabajos_hz": CORTE_PASABAJOS_HZ,
            "umbral_amplitud": UMBRAL_AMPLITUD,
            "muestras_totales": total_muestras,
            "duracion_s": total_muestras / SAMPLE_RATE,
            "bloques_perdidos": lector.bloques_perdidos,
        }
        with open(ruta_meta, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)

        print(f"\nDatos guardados en: {carpeta_sesion}")
        print(f"  - {ruta_wav}  (forma de onda cruda)")
        print(f"  - {ruta_csv}  (distancia vs. tiempo)")
        print(f"  - {ruta_meta}  (condiciones de la grabación)")
        if lector.bloques_perdidos:
            print(f"Bloques perdidos durante la sesión: {lector.bloques_perdidos}")


if __name__ == "__main__":
    main()

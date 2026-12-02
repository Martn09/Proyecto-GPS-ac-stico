from pathlib import Path

import numpy as np
from scipy.io import wavfile

from procesamiento.senal_deteccion import (
    FS,
    VELOCIDAD_SONIDO,
    crear_pulso_corto,
    crear_chirp_lineal,
    guardar_wav_estereo,
    medir_retardos_en_grabacion,
)


def retrasar_audio(canal_original, milisegundos_retraso):
    muestras_retraso = int(round((milisegundos_retraso / 1000.0) * FS))
    largo_total = len(canal_original)
    
    canal_retrasado = np.zeros(largo_total, dtype=np.float32)
    
    if muestras_retraso < largo_total:
        canal_retrasado[muestras_retraso:] = canal_original[:largo_total - muestras_retraso]
        
    return canal_retrasado

def simular_microfono(archivo_emisor, archivo_salida, retardo_L_ms, retardo_R_ms, snr_db):
    fs, audio_estereo = wavfile.read(archivo_emisor)
    
    canal_L = audio_estereo[:, 0].astype(np.float32) / 32767.0
    canal_R = audio_estereo[:, 1].astype(np.float32) / 32767.0
    
    # Aplicar el tiempo que tarda el sonido en viajar por el aire y debilitarse
    sonido_L_en_aire = retrasar_audio(canal_L, retardo_L_ms) * 0.60
    sonido_R_en_aire = retrasar_audio(canal_R, retardo_R_ms) * 0.45
    
    # El micrófono es mono, así que recibe la suma de ambos sonidos
    senal_limpia_en_mic = sonido_L_en_aire + sonido_R_en_aire
    
    # Calcular cuánto ruido blanco agregar según el SNR (Relación Señal a Ruido)
    muestras_con_sonido = senal_limpia_en_mic[senal_limpia_en_mic != 0]
    potencia_senal = np.mean(muestras_con_sonido ** 2)
    potencia_ruido = potencia_senal / (10 ** (snr_db / 10.0))
    desviacion_ruido = np.sqrt(potencia_ruido)
    
    ruido_blanco = np.random.normal(0.0, desviacion_ruido, len(senal_limpia_en_mic))
    
    # Sumar ruido y asegurar que no pase de -1.0 a 1.0
    grabacion_final = senal_limpia_en_mic + ruido_blanco
    grabacion_final = np.clip(grabacion_final, -1.0, 1.0)
    
    # Guardar archivo WAV simulado
    audio_16bits = (grabacion_final * 32767).astype(np.int16)
    wavfile.write(archivo_salida, fs, audio_16bits)
    print("Grabación simulada guardada:", archivo_salida)


if __name__ == "__main__":
    carpeta_simulacion = Path(__file__).resolve().parent

    # 1. Crear las dos señales base
    pulso = crear_pulso_corto()
    chirp_lineal = crear_chirp_lineal()
    
    # 2. Guardar los archivos WAV que reproducirán los parlantes
    archivo_emisor_pulso = carpeta_simulacion / "emisor_pulso_estereo.wav"
    archivo_emisor_chirp = carpeta_simulacion / "emisor_chirp_estereo.wav"
    archivo_mic_pulso = carpeta_simulacion / "sim_mic_pulso.wav"
    archivo_mic_chirp = carpeta_simulacion / "sim_mic_chirp.wav"
    idx_L, idx_R = guardar_wav_estereo(archivo_emisor_pulso, pulso)
    guardar_wav_estereo(archivo_emisor_chirp, chirp_lineal)
    
    # 3. Calcular cuánto tardaría el sonido si estamos a 3 m de L y 7 m de R
    distancia_L = 3.0
    distancia_R = 7.0
    retardo_real_L = (distancia_L / VELOCIDAD_SONIDO) * 1000.0
    retardo_real_R = (distancia_R / VELOCIDAD_SONIDO) * 1000.0
    
    print("\nRetardos reales esperados:")
    print(f"  Parlante L: {retardo_real_L:.3f} ms")
    print(f"  Parlante R: {retardo_real_R:.3f} ms\n")
    
    # 4. Crear grabaciones falsas con mucho ruido (SNR = 0 dB)
    simular_microfono(archivo_emisor_pulso, archivo_mic_pulso, retardo_real_L, retardo_real_R, snr_db=0)
    simular_microfono(archivo_emisor_chirp, archivo_mic_chirp, retardo_real_L, retardo_real_R, snr_db=0)
    
    # 5. Probar si el algoritmo encuentra los tiempos correctos
    medidos_pulso_L, medidos_pulso_R = medir_retardos_en_grabacion(archivo_mic_pulso, pulso, idx_L, idx_R)
    medidos_chirp_L, medidos_chirp_R = medir_retardos_en_grabacion(archivo_mic_chirp, chirp_lineal, idx_L, idx_R)
    
    # 6. Mostrar resultados en pantalla
    print("\n--- RESULTADOS CON PULSO CORTO ---")
    print(f"  L detectado: {np.mean(medidos_pulso_L):.3f} ms (Error: {abs(np.mean(medidos_pulso_L) - retardo_real_L):.3f} ms)")
    print(f"  R detectado: {np.mean(medidos_pulso_R):.3f} ms (Error: {abs(np.mean(medidos_pulso_R) - retardo_real_R):.3f} ms)")
    
    print("\n--- RESULTADOS CON CHIRP LINEAL ---")
    print(f"  L detectado: {np.mean(medidos_chirp_L):.3f} ms (Error: {abs(np.mean(medidos_chirp_L) - retardo_real_L):.3f} ms)")
    print(f"  R detectado: {np.mean(medidos_chirp_R):.3f} ms (Error: {abs(np.mean(medidos_chirp_R) - retardo_real_R):.3f} ms)")

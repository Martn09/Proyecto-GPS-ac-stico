# Sistema de Posicionamiento Acústico (GPS Acústico)

Proyecto semestral de **Métodos Numéricos** — Facultad de Ingeniería de Sistemas, Escuela Politécnica Nacional (EPN).

## Descripción general

Este repositorio contiene el firmware, los algoritmos de procesamiento numérico, los registros de datos crudos y la bitácora técnica de un sistema de localización en interiores basado en sonido. A partir de los tiempos de llegada de señales acústicas emitidas desde puntos conocidos y capturadas por un receptor autónomo, el sistema estima la posición de un usuario sin depender de señal satelital GPS:

* **Etapa 1 (Primer Parcial — 1D):** Localización sobre una línea recta de prueba ($\ge 8\text{ m}$) mediante dos parlantes cableados en configuración estéreo (canales izquierdo y derecho) y validación cuantitativa frente a referencias medidas con flexómetro.
* **Etapa 2 (Segundo Parcial — 2D/3D):** Reconstrucción de la trayectoria de una persona caminando dentro de un aula o auditorio con graderías utilizando al menos cuatro emisores.

## Arquitectura del sistema

1. **Subsistema Emisor:** Un computador o teléfono reproduce una señal diseñada por el grupo en formato `.wav` estéreo a través de dos parlantes cableados conectados al mismo reloj DAC para evitar desfases entre canales.
2. **Medio Acústico:** Propagación en aire con velocidad corregida según la temperatura ambiente registrada en cada sesión ($v(T) \approx 331.3 + 0.606\,T\text{ [m/s]}$).
3. **Subsistema Receptor:** Microcontrolador **ESP32 / ESP32-S3** acoplado a un micrófono MEMS digital mediante interfaz **I2S** ($f_s \ge 32\text{ kHz}$), encargado de capturar y almacenar/transmitir la forma de onda cruda con marcas de tiempo confiables, sin filtrado previo.
4. **Procesamiento Numérico (Python):** Calibración de la frecuencia de muestreo real ($f_{s,\text{real}}$), detección de arribos por correlación cruzada, refinamiento temporal sub-muestra (interpolación de Lagrange/splines y búsqueda de raíces de la derivada), cálculo de posición y análisis de propagación de errores mediante series de Taylor.

# 
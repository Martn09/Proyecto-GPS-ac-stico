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

## Ejecución de los scripts

Ejecuta estos comandos desde la raíz del repositorio. El emisor y el receptor
deben correr al mismo tiempo, cada uno en una terminal:

```bash
python emision/emisor_tono.py
python recepcion/receptor_distancia.py
```

El receptor guarda cada sesión dentro de `grabaciones/` en la raíz del
proyecto, independientemente del directorio desde el que se invoque. Para
cambiar esa ubicación, usa `--carpeta RUTA`.

La simulación se ejecuta como módulo para que Python encuentre el paquete de
procesamiento:

```bash
python -m simulacion.simulacion_microfono
```

Los archivos WAV generados quedan en `simulacion/`.

## Qué se midió y cómo

En la prueba se usó una laptop que reprodujo un tono de 4000 Hz (con `emisor_tono.py`) y un ESP32 con micrófono que lo grabó. El ESP32 tomó 32000 muestras por segundo y las mandó al computador como números enteros de 16 bits (int16).

La laptop y el ESP32 no compartían reloj, así que no se pudo saber cuánto tardó el sonido en llegar. Lo que sí se pudo saber fue cuánto cambió ese tiempo cuando se movió el micrófono. Por eso la distancia se calculó siempre a partir de la distancia inicial d₀, que se midió con cinta (1.0 m en la prueba):

**d = d₀ + c · Δt**

- **d**: la distancia en cada momento.
- **d₀**: la distancia inicial medida con cinta.
- **c**: la velocidad del sonido. Dependía de la temperatura: c = 331.3 · √(1 + T/273.15). A 18 °C dio 342.04 m/s.
- **Δt**: cuánto cambió el tiempo de llegada desde el inicio. Era positivo si el micrófono se alejaba.

### De dónde salió Δt

Del tono se usó su fase, que indicaba en qué punto de su ciclo estaba la onda. Una vuelta completa de la onda equivalía a 8.55 cm de distancia (es c/f). Si la fase cambiaba Δφ radianes:

**Δt = −Δφ / (2π · f)**, y entonces **d = d₀ − Δφ · c / (2π · f)**

El signo menos venía de cómo estaba programado el cálculo de la fase en el script.

Ejemplo con el CSV de la prueba: a los 5 segundos la fase había cambiado 31.97 rad. Entonces Δt = −31.97 / (2π · 4000) = −0.001272 s, y d = 1.0 + 342.04 · (−0.001272) = 0.565 m. En el CSV aparecía 0.56492, o sea que coincidió.

Más adelante se quería usar un chirp en lugar del tono. En ese caso Δt se sacaría de la muestra en la que llegara el chirp: Δt = (kₙ − k₀)/fs − n·P, donde kₙ es el número de muestra donde llega el chirp del ciclo n y P es el tiempo entre un chirp y el siguiente.

---

## Cómo afectó cada error al resultado (Taylor)

Se usó la serie de Taylor de primer orden. La idea fue simple: si cada dato tenía un error pequeño, el error en el resultado era la suma de cada uno de esos errores multiplicado por cuánto influía ese dato.

Para d = d₀ + c · Δt quedó:

**δd ≈ δd₀ + Δt · δc + c · δΔt**

- **δd₀**: error al medir con la cinta. Pasaba tal cual a todas las distancias.
- **Δt · δc**: error de la velocidad del sonido. Pesaba más mientras más lejos se estaba de la posición inicial.
- **c · δΔt**: error en el tiempo. Como c es grande (342 m/s), equivocarse una muestra (31.25 µs) daba 10.7 mm.

También apareció un término de segundo orden (δc · δΔt), pero valió 0.018 mm y se ignoró.

### Temperatura

La velocidad del sonido cambiaba con la temperatura, luego, se derivó c(T) y dio:

- c′ = c / (2 · (273.15 + T)) = **0.587 m/s por cada °C** (un 0.17 %).
- c″ = −c / (4 · (273.15 + T)²) = −0.001 m/s por °C².

Con el Taylor de segundo orden, c(T + δT) ≈ c + c′ · δT + ½ · c″ · δT². Se probó con δT = 1 °C:

| Término | Valor (m/s) |
|---|---|
| Parte lineal, c′ · δT | 0.58740 |
| Parte cuadrática, ½ · c″ · δT² | −0.00050 |
| Taylor de segundo orden | 0.58689 |
| Valor exacto, c(19) − c(18) | 0.58689 |

La parte cuadrática fue solo el 0.09 % de la lineal, así que se dejó el primer orden.

El efecto en la distancia fue (d − d₀)/c · c′ · δT. Con un desplazamiento de 0.5 m y un error de 1 °C dio **0.86 mm**.

### Relojes

La laptop y el ESP32 tenían cada uno su propio reloj y nunca iban exactamente a la misma velocidad. Esa diferencia se midió en ppm (partes por millón: 1 ppm es 1 segundo de diferencia cada millón de segundos). Aunque era diminuta, hacía que la distancia se fuera corriendo sola con el tiempo: **0.342 mm por segundo por cada ppm**, que son 20.5 mm en 60 segundos. Fue el error que más pesó.

### Resumen

| Fuente de error | Cómo influyó | Ejemplo |
|---|---|---|
| Cinta (d₀) | pasó igual | 5 mm de error dieron 5 mm |
| Temperatura | (d − d₀)/c · c′ | 1 °C y 0.5 m dieron 0.86 mm |
| Tiempo de llegada | se multiplicó por c | 1 muestra dio 10.7 mm |
| Relojes | c · tiempo transcurrido | 1 ppm en 60 s dio 20.5 mm |

---

## Predicción del error antes de medir

### Supuestos

Estos valores fueron supuestos y había que cambiarlos cuando se tuvieran los reales:

- Cinta: ±5 mm.
- Temperatura: ±1 °C.
- Se supuso que el micrófono se movería hasta 0.5 m de la posición inicial, durante 60 s.
- Relojes sin corregir: se supuso ±20 ppm para el ESP32 y ±50 ppm para la laptop.
- Relojes corregidos (midiendo antes la diferencia con el micrófono quieto): se supuso que quedaba un error de ±0.5 ppm.
- Ruido al ubicar el chirp: 0.03 muestras.

### Cómo se combinaron los errores

- **Error máximo (peor caso):** se sumaron los máximos de cada fuente, como si todo hubiera fallado a la vez.
- **Error típico:** se sumaron los cuadrados de cada error y se sacó la raíz. Era lo que se esperaba que pasara normalmente, porque era raro que todos fallaran al mismo tiempo y para el mismo lado.

Cuánto aportó cada fuente al error típico:

| Fuente | Aporte (mm) |
|---|---|
| Cinta | 2.9 |
| Temperatura | 0.5 |
| Relojes sin corregir | 638 |
| Relojes corregidos | 8.4 |
| Redondear a la muestra entera (solo chirp sin interpolar) | 4.4 |
| Ruido al ubicar el chirp (con interpolación) | 0.45 |

### Resultado

| Caso | Error típico | Error máximo |
|---|---|---|
| A. Fase, relojes sin corregir | ±63.8 cm | ±144 cm |
| B. Fase, relojes corregidos | ±0.89 cm | ±2.6 cm |
| C. Chirp con interpolación, relojes corregidos | ±0.89 cm | ±2.8 cm |
| D. Chirp sin interpolación, relojes corregidos | ±0.99 cm | ±3.7 cm |

Predicción para la bitácora: *con los supuestos de arriba, se esperaba un error de unos ±0.9 cm si se corregían los relojes (máximo 2.6 cm), y de unos ±64 cm si no se corregían.*

Para comprobar las cuentas se hizo una simulación con 200 000 casos al azar, variando todos los datos dentro de sus errores. Dio 8.89 mm de error típico en el caso B, contra 8.88 mm de la fórmula, así que coincidieron.

### Qué se mostró

- Lo que más pesó fueron los relojes. Si no se corregían, el error era enorme. Corregirlos era lo más importante.
- Mientras el error del reloj dominara, interpolar casi no mejoraba nada (los casos B y C salieron igual).
- El error de reloj crecía con el tiempo. En una prueba de 5 segundos, 1 ppm solo daba 1.7 mm.

---

## Prueba: 30-11-2026

La distancia en esa prueba fue de 0.533 m a 1.465 m. Se notaron tres cosas:

- **La temperatura:** los 18 °C se escribieron a mano al correr el script de Python. El firmware del ESP32 que se revisó no leía ningún sensor de temperatura. Quedó pendiente confirmar de dónde salió ese dato.
- **No se pudo medir el error de los relojes con esa sesión.** El micrófono ya se estaba moviendo desde el inicio y no hubo ningún momento quieto. Si los relojes hubieran estado desfasados 20 ppm, la distancia se habría corrido 0.43 m, casi la mitad de lo que se movió el micrófono. Para saberlo había que repetir la prueba con el micrófono quieto de 60 a 120 s: la pendiente de la distancia contra el tiempo sería c por la diferencia de relojes.
- **Saltos en el CSV:** hubo 23 momentos en que la señal bajó de intensidad (los espacios vacíos del CSV). Al volver, la distancia saltó hasta 4.4 cm, que es casi media longitud de onda (4.3 cm). Se pensó que fue por los rebotes del sonido en la sala, pero no se comprobó.

---

## Interpolación: encontrar el pico entre dos muestras

Al buscar en qué muestra llegaba el chirp (con la correlación cruzada), solo se tenían valores en muestras enteras. Pero el pico real casi nunca caía justo en una muestra, quedaba entre dos. Con los valores que rodeaban al máximo se ajustó una curva y se buscó dónde estaba su punto más alto.

**Parábola con 3 puntos.** Con y₋₁, y₀ y y₊₁ (el valor antes del máximo, el máximo y el valor después), el pico quedaba a una distancia δ del máximo entero:

δ = (y₋₁ − y₊₁) / (2 · (y₋₁ − 2·y₀ + y₊₁))

**Lagrange con 5 puntos.** Se armó el polinomio que pasaba exactamente por 5 puntos alrededor del máximo, se derivó y se buscó dónde la derivada valía cero (con `numpy.roots`).

### Prueba

Se generó un chirp con un retardo conocido exactamente (entre 12 y 17 muestras, con decimales), se le sumó ruido y se midió cuánto se equivocaba cada método. El ruido se midió con el SNR: qué tan fuerte era la señal comparada con el ruido (0 dB era igual de fuerte, 20 dB era mucho más fuerte la señal).

Error de cada método, en mm de camino (1 muestra son 10.7 mm):

| Método | SNR 20 dB | SNR 0 dB | SNR −10 dB |
|---|---|---|---|
| Sin interpolar (muestra entera) | 3.10 | 3.12 | 3.28 |
| Parábola de 3 puntos | 0.19 | 0.37 | 1.01 |
| Lagrange de 5 puntos | 0.07 | 0.32 | 0.98 |
| Spline de Danny | 0.25 | 0.40 | 1.02 |

Interpolar bajó el error entre 3 y 44 veces. Con buena señal, Lagrange fue el mejor. Con mucho ruido los tres métodos se parecieron, porque ahí el ruido pesó más que el método.

Una cosa sobre el simulador de Danny: redondeaba el retardo a muestras enteras, entonces no podía probar la interpolación. Para esta prueba se usó un chirp calculado directamente con el retardo exacto.

---

## Ejercicio: posición en 2D y 3D

El montaje tenía un solo emisor, así que esto no fue lo que se midió. Se hizo porque el enunciado lo pedía, con posiciones inventadas.

Si hubiera habido varios emisores, cada diferencia de tiempo de llegada entre dos de ellos habría definido una curva (una hipérbola) donde podía estar el micrófono. El micrófono estaría donde se cruzaran todas esas curvas. Se resolvió con el método de Newton: se partió de una posición cualquiera y se fue corrigiendo hasta que las ecuaciones se cumplieron. Para 2D hacían falta al menos 3 emisores y para 3D al menos 4.

Se probó con una sala de 5 × 4 m. Sin ruido, el método encontró la posición exacta. Al agregarle ruido a los tiempos de llegada:

| Caso | Ruido en cada tiempo | Error en la posición |
|---|---|---|
| 2D | 10 µs | 3.2 mm |
| 2D | 31.25 µs (una muestra) | 10.1 mm |
| 3D | 10 µs | 6.1 mm |
| 3D | 31.25 µs (una muestra) | 19.1 mm |

El error creció en proporción al ruido, y 3D salió peor que 2D. Fue solo un punto de la sala; en otros puntos el resultado habría cambiado.

---


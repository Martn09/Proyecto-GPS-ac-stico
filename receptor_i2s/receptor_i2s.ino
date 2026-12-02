/*
 * Receptor I2S para el proyecto "GPS acústico".
 *
 * Lee el micrófono digital INMP441 por I2S y transmite las muestras
 * CRUDAS (sin filtrar) junto con una marca de tiempo propia del ESP32
 * (micros()) por el puerto serie USB, en un protocolo binario simple.
 *
 * Conexiones (las que ya tienes armadas):
 *   INMP441 VDD  -> 3.3V
 *   INMP441 GND  -> GND
 *   INMP441 L/R  -> GND      (selecciona canal IZQUIERDO del bus I2S)
 *   INMP441 WS   -> GPIO25
 *   INMP441 SCK  -> GPIO26
 *   INMP441 SD   -> GPIO22
 *
 * Board: "ESP32 Dev Module" (arduino-esp32 core 2.x). Si usas el core 3.x
 * (IDF5), el driver legacy driver/i2s.h puede venir marcado como
 * deprecado; sigue funcionando, pero si da problemas de compilación la
 * alternativa es reescribir la captura con la clase nueva `ESP_I2S.h`
 * (I2SClass), que tiene una API muy parecida.
 *
 * Protocolo de cada bloque enviado por Serial (little-endian):
 *   [0]      0xAA                  byte de sincronismo
 *   [1..4]   uint32  seq           número de bloque (se incrementa 1 a 1)
 *   [5..8]   uint32  t_us          micros() de la PRIMERA muestra del bloque
 *   [9..10]  uint16  n             número de muestras en el bloque (N_MUESTRAS)
 *   [11..]   int16[n] muestras     muestras crudas de 16 bits, ya escaladas
 *   [last]   uint8   checksum      XOR de todos los bytes anteriores (desde seq)
 */

#include <driver/i2s.h>

// ---------- Configuración ----------
#define I2S_PORT        I2S_NUM_0
#define PIN_WS          25      // word select / LRCL
#define PIN_SCK         26      // bit clock / BCLK
#define PIN_SD          22      // data in (DOUT del micrófono)

#define SAMPLE_RATE     32000   // Hz, cumple el mínimo pedido en el proyecto (32 kHz)
#define N_MUESTRAS      256     // muestras por bloque enviado
#define SERIAL_BAUD     921600

static int32_t i2s_read_buf[N_MUESTRAS];
static int16_t out_buf[N_MUESTRAS];
static uint32_t seq = 0;

void setup_i2s() {
  i2s_config_t i2s_config = {
    .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
    .sample_rate = SAMPLE_RATE,
    .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,
    .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,   // L/R a GND => canal izquierdo
    .communication_format = I2S_COMM_FORMAT_STAND_I2S,
    .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
    .dma_buf_count = 8,
    .dma_buf_len = N_MUESTRAS,
    .use_apll = false,
    .tx_desc_auto_clear = false,
    .fixed_mclk = 0
  };

  i2s_pin_config_t pin_config = {
    .bck_io_num = PIN_SCK,
    .ws_io_num = PIN_WS,
    .data_out_num = I2S_PIN_NO_CHANGE,
    .data_in_num = PIN_SD
  };

  i2s_driver_install(I2S_PORT, &i2s_config, 0, NULL);
  i2s_set_pin(I2S_PORT, &pin_config);
  i2s_zero_dma_buffer(I2S_PORT);
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  delay(200);
  setup_i2s();
}

void send_block(uint32_t t_us) {
  uint8_t header[11];
  header[0] = 0xAA;
  memcpy(&header[1], &seq, 4);
  memcpy(&header[5], &t_us, 4);
  uint16_t n = N_MUESTRAS;
  memcpy(&header[9], &n, 2);

  // checksum XOR sobre seq, t_us, n y todas las muestras
  uint8_t chk = 0;
  for (int i = 1; i < 11; i++) chk ^= header[i];
  const uint8_t* bytes = (const uint8_t*)out_buf;
  for (int i = 0; i < N_MUESTRAS * 2; i++) chk ^= bytes[i];

  Serial.write(header, 11);
  Serial.write((const uint8_t*)out_buf, N_MUESTRAS * 2);
  Serial.write(&chk, 1);

  seq++;
}

void loop() {
  size_t bytes_read = 0;
  // Se toma el tiempo justo antes de leer: es la marca de tiempo de la
  // primera muestra del bloque (con el jitter propio del DMA, que es
  // pequeño frente al tamaño de bloque usado aquí).
  uint32_t t_us = micros();

  i2s_read(I2S_PORT, (void*)i2s_read_buf, sizeof(i2s_read_buf), &bytes_read, portMAX_DELAY);

  int n = bytes_read / sizeof(int32_t);
  for (int i = 0; i < n; i++) {
    // El INMP441 entrega 24 bits justificados a la izquierda dentro de
    // la palabra de 32 bits. Tomando los 16 bits más significativos se
    // obtiene directamente una muestra PCM de 16 bits con signo.
    out_buf[i] = (int16_t)(i2s_read_buf[i] >> 16);
  }

  send_block(t_us);
}

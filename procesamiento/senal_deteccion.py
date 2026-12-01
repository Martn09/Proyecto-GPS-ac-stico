import numpy as np                                                                                                               
from scipy.io import wavfile                                                                                                     
from scipy.signal import chirp, correlate                                                                                        
from scipy.interpolate import CubicSpline                                                                                        
                                                                                                                                 
                                                                                                                                 
FS = 44100              # Frecuencia de muestreo (44,100 muestras por segundo)                                                   
VELOCIDAD_SONIDO = 343.0  # Metros por segundo (a ~20 °C)                                                                        
DURACION_CICLO = 1.0    # Cada ciclo dura 1 segundo                                                                              
NUM_CICLOS = 5          # Cantidad de veces que se repite el ciclo                                                               
                                                                                                                                 
                                                                                                                                 
def crear_pulso_corto():                                                                                                         
    duracion = 0.002                                                                                                             
    cantidad_muestras = int(FS * duracion)                                                                                       
                                                                                                                                 
    # Vector de tiempo                                                                                                           
    tiempo = np.arange(cantidad_muestras) / FS                                                                                   
                                                                                                                                 
    # Onda senoidal de 4000 Hz suavizada en los bordes para evitar clics                                                         
    onda = np.sin(2 * np.pi * 4000 * tiempo)                                                                                     
    ventana_suave = np.hanning(cantidad_muestras)                                                                                
    pulso = onda * ventana_suave                                                                                                 
                                                                                                                                 
    # Normalizar para que el valor máximo sea 1.0                                                                                
    valor_maximo = np.max(np.abs(pulso))                                                                                         
    pulso = pulso / valor_maximo                                                                                                 
                                                                                                                                 
    return pulso                                                                                                                 
                                                                                                                                 
def crear_chirp_lineal():                                                                                                        
    duracion = 0.030  # 30 milisegundos                                                                                          
    cantidad_muestras = int(FS * duracion)                                                                                       
                                                                                                                                 
    # Vector de tiempo                                                                                                           
    tiempo = np.arange(cantidad_muestras) / FS                                                                                   
                                                                                                                                 
    # Barrido de frecuencia desde 1,000 Hz hasta 10,000 Hz                                                                       
    barrido = chirp(tiempo, f0=1000, f1=10000, t1=duracion, method='linear')                                                     
    ventana_suave = np.hanning(cantidad_muestras)                                                                                
    senal_chirp = barrido * ventana_suave                                                                                        
                                                                                                                                 
    # Normalizar para que el valor máximo sea 1.0                                                                                
    valor_maximo = np.max(np.abs(senal_chirp))                                                                                   
    senal_chirp = senal_chirp / valor_maximo                                                                                     
                                                                                                                                 
    return senal_chirp                                                                                                           
                                                                                                                                 
def guardar_wav_estereo(nombre_archivo, senal_base):                                                                             
    muestras_por_ciclo = int(FS * DURACION_CICLO)                                                                                
    muestras_totales = muestras_por_ciclo * NUM_CICLOS                                                                           
                                                                                                                                 
    # Creamos dos arreglos llenos de ceros (silencio) para toda la duración                                                      
    canal_izquierdo = np.zeros(muestras_totales, dtype=np.float32)                                                               
    canal_derecho = np.zeros(muestras_totales, dtype=np.float32)                                                                 
                                                                                                                                 
    # En qué momento dentro de cada segundo suena cada parlante                                                                  
    inicio_L_en_ciclo = int(FS * 0.05)  # A los 50 ms (0.05 s)                                                                   
    inicio_R_en_ciclo = int(FS * 0.55)  # A los 550 ms (0.55 s)                                                                  
    largo_senal = len(senal_base)                                                                                                
                                                                                                                                 
    # Llenamos ciclo por ciclo                                                                                                   
    for ciclo in range(NUM_CICLOS):                                                                                              
        inicio_de_este_ciclo = ciclo * muestras_por_ciclo                                                                        
                                                                                                                                 
        # Pegar señal en canal izquierdo                                                                                         
        pos_L = inicio_de_este_ciclo + inicio_L_en_ciclo                                                                         
        canal_izquierdo[pos_L : pos_L + largo_senal] = senal_base * 0.8                                                          
                                                                                                                                 
        # Pegar señal en canal derecho                                                                                           
        pos_R = inicio_de_este_ciclo + inicio_R_en_ciclo                                                                         
        canal_derecho[pos_R : pos_R + largo_senal] = senal_base * 0.8                                                            
                                                                                                                                 
    # Unir ambos canales en una tabla de 2 columnas (Izquierdo, Derecho)                                                         
    audio_estereo = np.zeros((muestras_totales, 2), dtype=np.float32)                                                            
    audio_estereo[:, 0] = canal_izquierdo                                                                                        
    audio_estereo[:, 1] = canal_derecho                                                                                          
                                                                                                                                 
    # Convertir de decimales (-1.0 a 1.0) a enteros de 16 bits para formato WAV                                                  
    audio_16bits = (audio_estereo * 32767).astype(np.int16)                                                                      
    wavfile.write(nombre_archivo, FS, audio_16bits)                                                                              
                                                                                                                                 
    print("Archivo emisor guardado:", nombre_archivo)                                                                            
    return inicio_L_en_ciclo, inicio_R_en_ciclo                                                                                  
                                                                                                                                 
def refinar_pico_submuestra(correlacion, indice_pico):                                                                           
    # Verificar que no estemos pegados a los bordes del arreglo                                                                  
    if indice_pico < 2 or indice_pico >= len(correlacion) - 2:                                                                   
        return float(indice_pico)                                                                                                
                                                                                                                                 
    # Tomar 5 puntos vecinos alrededor del pico más alto                                                                         
    puntos_x = np.array([indice_pico - 2, indice_pico - 1, indice_pico, indice_pico + 1, indice_pico + 2], dtype=np.float64)     
    puntos_y = correlacion[indice_pico - 2 : indice_pico + 3]                                                                    
                                                                                                                                 
    # Ajustar una curva suave (Spline Cúbico) y buscar dónde su derivada es cero                                                 
    curva = CubicSpline(puntos_x, puntos_y)                                                                                      
    derivada = curva.derivative()                                                                                                
    posibles_raices = derivada.roots()                                                                                           
                                                                                                                                 
    # Elegir la raíz que esté justo alrededor del pico                                                                           
    for raiz in posibles_raices:                                                                                                 
        if (indice_pico - 1) <= raiz <= (indice_pico + 1):                                                                       
            return float(raiz)                                                                                                   
                                                                                                                                 
    return float(indice_pico)                                                                                                    
                                                                                                                                 
def medir_retardos_en_grabacion(archivo_grabacion, senal_referencia, idx_emision_L, idx_emision_R):                              
    fs, grabacion_enteros = wavfile.read(archivo_grabacion)                                                                      
    grabacion = grabacion_enteros.astype(np.float64) / 32767.0                                                                   
                                                                                                                                 
    # Correlación cruzada: busca dónde se parece la grabación a la señal original                                                
    correlacion = np.abs(correlate(grabacion, senal_referencia, mode='valid'))                                                   
                                                                                                                                 
    muestras_por_ciclo = int(fs * DURACION_CICLO)                                                                                
    ventana_busqueda = int(fs * 0.15)  # Buscar durante 150 ms después de emitir                                                 
                                                                                                                                 
    lista_retardos_L = []                                                                                                        
    lista_retardos_R = []                                                                                                        
                                                                                                                                 
    for ciclo in range(NUM_CICLOS):                                                                                              
        inicio_ciclo = ciclo * muestras_por_ciclo                                                                                
                                                                                                                                 
        # --- 1. Buscar llegada del Parlante Izquierdo (L) ---                                                                   
        desde_L = inicio_ciclo + idx_emision_L                                                                                   
        hasta_L = desde_L + ventana_busqueda                                                                                     
        pedazo_L = correlacion[desde_L : hasta_L]                                                                                
                                                                                                                                 
        pico_entero_L = np.argmax(pedazo_L)                                                                                      
        pico_exacto_L = refinar_pico_submuestra(pedazo_L, pico_entero_L)                                                         
        tiempo_ms_L = (pico_exacto_L / fs) * 1000.0                                                                              
        lista_retardos_L.append(tiempo_ms_L)                                                                                     
                                                                                                                                 
        # --- 2. Buscar llegada del Parlante Derecho (R) ---                                                                     
        desde_R = inicio_ciclo + idx_emision_R                                                                                   
        hasta_R = desde_R + ventana_busqueda                                                                                     
        pedazo_R = correlacion[desde_R : hasta_R]                                                                                
                                                                                                                                 
        pico_entero_R = np.argmax(pedazo_R)                                                                                      
        pico_exacto_R = refinar_pico_submuestra(pedazo_R, pico_entero_R)                                                         
        tiempo_ms_R = (pico_exacto_R / fs) * 1000.0                                                                              
        lista_retardos_R.append(tiempo_ms_R)                                                                                     
                                                                                                                                 
    return np.array(lista_retardos_L), np.array(lista_retardos_R)                                                                






























































































































































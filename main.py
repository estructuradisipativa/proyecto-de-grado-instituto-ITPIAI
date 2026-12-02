from machine import Pin, I2C
from HCSR04 import HCSR04
from i2c_lcd import I2cLcd
from time import sleep
import machine
import time
import json
import os
import uasyncio as asyncio
import micropython
import math


# Configuración del sensor ultrasónico
ultrasonico = HCSR04(trigger_pin=23, echo_pin=22)  # Cambia los pines según tu configuración
# Configuración de I2C (asegúrate de que los pines coincidan con tu microcontrolador)
i2c = I2C(0, scl=Pin(16), sda=Pin(17), freq=400000)
# Dirección I2C del LCD
I2C_ADDR = 0x27
# Inicializa la pantalla LCD (2 líneas, 16 caracteres)
lcd = I2cLcd(i2c, I2C_ADDR, 2, 16)

# Configuración de pines de teclado matricial 4x4
F1 = Pin(13, Pin.OUT)
F2 = Pin(12, Pin.OUT)
F3 = Pin(14, Pin.OUT)
F4 = Pin(27, Pin.OUT)
C1 = Pin(26, Pin.IN, Pin.PULL_DOWN)
C2 = Pin(25, Pin.IN, Pin.PULL_DOWN)
C3 = Pin(33, Pin.IN, Pin.PULL_DOWN)
C4 = Pin(32, Pin.IN, Pin.PULL_DOWN)

# pines de control
fusible = Pin(4, Pin.IN, Pin.PULL_UP) #pin conetado a GND, es para evitar que se quede atrapado en unn bucle en caso de no poder sobreescribir otro código
entrada = Pin(5, Pin.OUT, value=1) #controla bomba in
salida = Pin(18, Pin.OUT, value=1) #controla bomba out 
boton_entrada = Pin(21, Pin.IN, Pin.PULL_UP) # entrada de señal externa para bomba in
boton_salida = Pin(19, Pin.IN, Pin.PULL_UP) #entrada de señal externa para bomba out
#
diccionario = "diccionario.json"

portapapeles_diccionario = {
    "diametro tanque" : None ,#desde aquí
    "alt fondo conico" : None ,
    "altura cilindro" : None,
    "altura sensor" : None,# hasta aquí son medidas del tanque

    "modo func. in" : None,
    "modo func. out" : None,

    "nivel para in" : None,# modo func. in = nivel
    "histeresis in" : None,
    "nivel para out" : None,# modo func. out = nivel
    "histeresis out" : None,
 # modo func. in = pulsos externo
    "retardo TON in" : None,# reatdo en la conexión
    "retardo TOFF in" : None,# retardo en la desconexión
    "tiempo TP in" : None, # conexión de un solo pulso
    "log. invert in" : None, #logica invertida, si etstá activo entrada 1 será 0 y bicebersa
 # modo func. out = pulsos externo
    "retardo TON out" : None, # reatdo en la conexión
    "retardo TOFF out" : None, # retardo en la desconexión
    "tiempo TP out" : None, # conexión de un solo pulso
    "log. invert out" : None, #logica 
 # modo func. in = temporizado
    "tiempo on in": None,   #→ ms que entrada permanece ON
    "tiempo off in": None,  #→ ms que entrada permanece OFF
    "tiempo on out": None,  #→ ms que salida permanece ON
    "tiempo off out": None  #→ ms que salida permanece OFF
    }
copia_menu = {}
datos_variables = {
    "nivel actual" : 0,
    "cantidad de litros" : 0,
    "estado de bomba in" : None,
    "estado de bomba out" : None
}


# Botón de parada en GPIO 15 con pull-up interno (GND al pulsar)
TIEMPO_ANTIRREBOTE_MS = 50
ultimo_evento_ms = 0
parada_solicitada = False
inicializado = False

def _confirmar_parada(_):
    # Espera y verifica que el botón sigue pulsado (descarta ruido)
    global parada_solicitada
    time.sleep_ms(30)
    if boton_parada.value() == 0:
        parada_solicitada = True

def _manejador_interrupcion(pin):
    # Filtra rebotes y delega la confirmación fuera de la interrupción
    global ultimo_evento_ms
    ahora_ms = time.ticks_ms()
    if time.ticks_diff(ahora_ms, ultimo_evento_ms) < TIEMPO_ANTIRREBOTE_MS:
        return
    ultimo_evento_ms = ahora_ms
    micropython.schedule(_confirmar_parada, 0)





def bomba_in_(instruccion):
    """Controla la bomba de entrada.
    si se controla con un rele de lógica invertida entonces on = 0 y off = 1
    si se controla con un rele de lógica directa entonces on = 1 y off = 0"""
    if instruccion == "on":
        entrada.value(0)
        if datos_variables["estado de bomba in"] != "on":
            datos_variables["estado de bomba in"] = "on"
            print("bomba in encendida")
    elif instruccion == "off":
        entrada.value(1)
        if datos_variables["estado de bomba in"] != "off":
            datos_variables["estado de bomba in"] = "off"
            print("bomba in apagada")
    else:
        print("instrucción no reconocida para bomba in:", instruccion)

def bomba_out_(instruccion):
    """Controla la bomba de salida.
    si se controla con un rele de lógica invertida entonces on = 0 y off = 1
    si se controla con un rele de lógica directa entonces on = 1 y off = 0"""
    if instruccion == "on":
        salida.value(0)
        if datos_variables["estado de bomba out"] != "on":
            datos_variables["estado de bomba out"] = "on"
            print("bomba out encendida")
    elif instruccion == "off":
        salida.value(1)
        if datos_variables["estado de bomba out"] != "off":
            datos_variables["estado de bomba out"] = "off"
            print("bomba out apagada")
    else:
        print("instrucción no reconocida para bomba out:", instruccion)

def evaluar_entero(s):
    try:
        int(s)
        return True
    except ValueError:
        return False



def escribir_en_la_pantalla(F1 = " ",F2 = " "):
#    lcd.clear()
    if F1 != " " :
        lcd.move_to(0, 0)
        lcd.putstr("                ")
        lcd.move_to(0, 0)
        lcd.putstr(F1)
    if F2 != " " :
        lcd.move_to(0, 1)
        lcd.putstr("                ")
        lcd.move_to(0, 1)
        lcd.putstr(F2)


def pulsando(numeros = True, navegacion = True):
    """Lee el teclado matricial. CON DELAY para evitar rebotes y lecturas múltiples."""
    global inicializado
    tiempo = 0.3  # DELAY para evitar rebotes
    while True:
        if numeros:
            F1.value(1), F2.value(0), F3.value(0), F4.value(0)
            if C1.value() == 1 :
                sleep(tiempo)
                return 1
            elif C2.value() == 1 :
                sleep(tiempo)
                return 2
            elif C3.value() == 1 :
                sleep(tiempo)
                return 3
            F1.value(0), F2.value(1), F3.value(0), F4.value(0)
            if C1.value() == 1 :
                sleep(tiempo)
                return 4
            elif C2.value() == 1 :
                sleep(tiempo)
                return 5
            elif C3.value() == 1 :
                sleep(tiempo)
                return 6
            F1.value(0), F2.value(0), F3.value(1), F4.value(0)
            if C1.value() == 1 :
                sleep(tiempo)
                return 7
            elif C2.value() == 1 :
                sleep(tiempo)
                return 8
            elif C3.value() == 1 :
                sleep(tiempo)
                return 9
            F1.value(0), F2.value(0), F3.value(0), F4.value(1)
            if C2.value() == 1 :
                sleep(tiempo)
                return 0
        if navegacion:
            F1.value(1), F2.value(0), F3.value(0), F4.value(0)
            if C4.value() == 1 :
                sleep(tiempo)
                return "izquierda" #A
            F1.value(0), F2.value(1), F3.value(0), F4.value(0)
            if C4.value() == 1 :
                sleep(tiempo)
                return "derecha" #B
            F1.value(0), F2.value(0), F3.value(1), F4.value(0)
            if C4.value() == 1 :
                sleep(tiempo)
                return "seleccionar" #C
            F1.value(0), F2.value(0), F3.value(0), F4.value(1)
            if C1.value() == 1 :
                sleep(tiempo)
                return "*"#*
            elif C3.value() == 1 :
                sleep(tiempo)
                return "#" #"#"
            elif C4.value() == 1 :
                sleep(tiempo)
                return "borrar" #D
        sleep(0.02)# DELAY global para evitar CPU burn


async def pulsando_asincrono(numeros = True, navegacion = True):
    """Lee el teclado matricial. CON DELAY para evitar rebotes y lecturas múltiples."""
    print("pulsando_asincrono")
    global inicializado
    tiempo = 0.3  # DELAY para evitar rebotes
    while True:
        if numeros:
            F1.value(1), F2.value(0), F3.value(0), F4.value(0)
            if C1.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 1
            elif C2.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 2
            elif C3.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 3
            F1.value(0), F2.value(1), F3.value(0), F4.value(0)
            if C1.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 4
            elif C2.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 5
            elif C3.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 6
            F1.value(0), F2.value(0), F3.value(1), F4.value(0)
            if C1.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 7
            elif C2.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 8
            elif C3.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 9
            F1.value(0), F2.value(0), F3.value(0), F4.value(1)
            if C2.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return 0
        if navegacion:
            F1.value(1), F2.value(0), F3.value(0), F4.value(0)
            if C4.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return "izquierda" #A
            F1.value(0), F2.value(1), F3.value(0), F4.value(0)
            if C4.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return "derecha" #B
            F1.value(0), F2.value(0), F3.value(1), F4.value(0)
            if C4.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return "seleccionar" #C
            F1.value(0), F2.value(0), F3.value(0), F4.value(1)
            if C1.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return "*"#*
            elif C3.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return "#" #"#"
            elif C4.value() == 1 :
                await asyncio.sleep_ms(int(tiempo*1000))
                return "borrar" #D
        await asyncio.sleep_ms(20) # DELAY global para evitar CPU burn


def leer_teclado(numeros_in = True, navegacion_in = True, limite = 5):
    """Lee entrada del teclado. Retorna solo números válidos o comandos."""
    entrada = ""
    salida = ""
    while True:
        if len(salida) >= limite:
            entrada = pulsando(numeros=False, navegacion=navegacion_in)
        else:
            entrada = pulsando(numeros_in, navegacion_in)
        
        if isinstance(entrada, int):
            salida = salida + str(entrada)
            lcd.putstr(str(entrada))
            print(salida)
        elif entrada == "seleccionar" :
            # Solo retorna si hay algo en salida
            if len(salida) > 0:
                return salida
            else:
                print("no hay nada que seleccionar")
            # Si presiona seleccionar sin escribir nada, lo ignora
        elif entrada == "borrar" :
            # Borra la línea completa
            salida = entrada
            print("borrador")
#            lcd.clear()  # Limpia LCD
            print(salida)
            return salida
        else:
            print("entrada no reconocida:", entrada)


async def leer_teclado_asincrono(numeros_in = True, navegacion_in = True, limite = 5):
    """Lee entrada del teclado. Retorna solo números válidos o comandos."""
    entrada = ""
    salida = ""
    while True:
        if len(salida) >= limite:
            entrada = await pulsando_asincrono(numeros=False, navegacion=navegacion_in)
        else:
            entrada = await pulsando_asincrono(numeros_in, navegacion_in)
        
        if isinstance(entrada, int):
            salida = salida + str(entrada)
            lcd.putstr(str(entrada))
            print(salida)
        elif entrada == "seleccionar" :
            # Solo retorna si hay algo en salida
            if len(salida) > 0:
                return salida
            else:
                print("no hay nada que seleccionar")
            # Si presiona seleccionar sin escribir nada, lo ignora
        elif entrada == "borrar" :
            # Borra la línea completa
            salida = entrada
            print("borrador")
#            lcd.clear()  # Limpia LCD
            print(salida)
            return salida
        else:
            print("entrada no reconocida:", entrada)


def entrada_datos_diccionario(i, j):
    """Entrada de datos numéricos en el diccionario."""
    entrada = ""
    lcd.clear()
    escribir_en_la_pantalla(i, j)
    lcd.show_cursor()
    lcd.blink_cursor_on()
    
    while portapapeles_diccionario[i] == None :
        entrada = leer_teclado(numeros_in=True, navegacion_in=True, limite=5)
        
        if entrada == "borrar":
            lcd.clear()
            escribir_en_la_pantalla(i, j)
            entrada = ""
            print("borrador")
        elif evaluar_entero(entrada):
            portapapeles_diccionario[i] = entrada
            with open(diccionario, "w") as f:
                json.dump(portapapeles_diccionario, f)
                print("Guardado:", portapapeles_diccionario)
                lcd.clear()
            entrada = ""
            print(i, "guardado con valor:", portapapeles_diccionario[i])
            break  # Sale del while una vez guardado
        else:
            print("error: entrada no es entero")
            entrada = ""
            lcd.clear()
            escribir_en_la_pantalla(i, j)
#        sleep(0.3)

async def entrada_datos_diccionario_asincrono(i, j):
    """Entrada de datos numéricos en el diccionario."""
    global copia_menu
    entrada = ""
    lcd.clear()
    escribir_en_la_pantalla(i, j)
    lcd.show_cursor()
    lcd.blink_cursor_on()
    copia_menu[i] = None
    
    while copia_menu[i] == None :
        entrada = await leer_teclado_asincrono(numeros_in=True, navegacion_in=True, limite=5)
        
        if entrada == "borrar":
            lcd.clear()
            escribir_en_la_pantalla(i, j)
            entrada = ""
            print("borrador")
        elif evaluar_entero(entrada):
            copia_menu[i] = entrada
            with open(diccionario, "w") as f:
                json.dump(copia_menu, f)
                print("Guardado:", copia_menu)
                lcd.clear()
            entrada = ""
            print(i, "guardado con valor:", copia_menu[i])
            break  # Sale del while una vez guardado
        else:
            print("error: entrada no es entero")
            entrada = ""
            lcd.clear()
            escribir_en_la_pantalla(i, j)

ModosDeFuncionamiento = ( "    Nivel     " , "pulsos externo" , " temporizado  " , " deshabilitar " )
MenuPrincipal = ( " res. tanque  ", " res. bomba in", "res. bomba out", " res. general ", "    salir     ")
bombas = ( "   bomba in   " , "   bomba out  " )
modos_de_logica = ( " desactivado  " , "   activado   " , " desactivado  " , "   activado   " )

def navegacion_menu_opciones(i, j):
    """Navega por un menú de opciones."""
    global inicializado, ModosDeFuncionamiento , MenuPrincipal, modos_de_logica
    N = 0
    entrada = ""
    lcd.hide_cursor()
    lcd.blink_cursor_off()
    while True:
        entrada = ""
        escribir_en_la_pantalla(j, "<" + i[N] + ">")
#        sleep(0.3)
        while entrada == "":
            entrada = pulsando(numeros=False, navegacion=True)
            if entrada == "derecha" :
                N = N + 1
                if (len(i) - 1) < N :
                    N = 0
            elif entrada == "izquierda" :
                N = N - 1
                if N < 0 :
                    N = len(i) - 1
            elif entrada == "seleccionar" :
                lcd.clear()
                return i[N]
            elif entrada == "borrar" :
                print("no se si poner algo aquí")


async def navegacion_menu_opciones_asincrono(i, j):
    """Navega por un menú de opciones."""
    print("navegacion_menu_opciones_asincrono")
    global inicializado, ModosDeFuncionamiento , MenuPrincipal, modos_de_logica
    N = 0
    entrada = ""
    lcd.hide_cursor()
    lcd.blink_cursor_off()
    while True:
        entrada = ""
        escribir_en_la_pantalla(j, "<" + i[N] + ">")
#        sleep(0.3)
        while entrada == "":
            entrada = await pulsando_asincrono(numeros=False, navegacion=True)
            if entrada == "derecha" :
                N = N + 1
                if (len(i) - 1) < N :
                    N = 0
            elif entrada == "izquierda" :
                N = N - 1
                if N < 0 :
                    N = len(i) - 1
            elif entrada == "seleccionar" :
                lcd.clear()
                return i[N]
            elif entrada == "borrar" :
                print("no se si poner algo aquí")



def calcular_litros_tanque(distancia_sensor_cm, config):
    """
    Calcula litros en tanque composite (cilindro superior + cono invertido inferior).
    
    Args:
        distancia_sensor_mm: distancia medida por el sensor (mm)
        config: diccionario con los datos del tanque
            - "diametro tanque": diámetro (mm)
            - "alt fondo conico": altura del cono invertido (mm)
            - "altura cilindro": altura de la sección cilíndrica (mm)
            - "diam. boquilla": diámetro de salida (se ignora en cálculo volumétrico)
            - "altura sensor": altura del sensor sobre el fondo del tanque (mm)
    
    Returns:
        float: volumen en litros, o None si los datos son inválidos
    """
    
    # Validar datos
    if not all([config.get(k) for k in ["diametro tanque", "alt fondo conico", "altura cilindro", "altura sensor"]]):
        return None
    
    d_tanque = float(int(config["diametro tanque"]))
    h_cono = float(int(config["alt fondo conico"]))
    h_cilindro = float(int(config["altura cilindro"]))
    h_sensor = float(int(config["altura sensor"]))
    
    radio = d_tanque / 2
    # Altura total del tanque (desde el fondo del cono hasta la parte superior)
    h_total = h_cono + h_cilindro
    # Altura del líquido medida desde el fondo del cono
    h_liquido = h_sensor + h_cilindro + h_cono - distancia_sensor_cm
    # Si no hay líquido o está fuera de rango
    if h_liquido <= 0:
        print("error: altura de líquido <= 0, tanque vacío o sensor mal colocado")
        return 0.0
    if h_liquido >= h_total:
        h_liquido = h_total  # Limitar al máximo
        print("error: liquido supera altura total del tanque")
#        volumen_mm3 = 0
    # Caso 1: El líquido solo llena parte del cono
#    return round(h_liquido, 3)
    if h_liquido <= h_cono:
        # Volumen de cono invertido: V = (1/3) * π * r² * h
        # Pero el radio varía con la altura, hay que usar similar
        radio_en_liquido = (radio * h_liquido) / h_cono
        volumen_mm3 = (1/3) * math.pi * (radio_en_liquido ** 2) * h_liquido
    # Caso 2: El cono está lleno, el líquido sube por el cilindro
    else:
        # Volumen del cono completo
        volumen_cono = (1/3) * math.pi * (radio ** 2) * h_cono
        # Altura del líquido en el cilindro
        h_cilindro_lleno = h_liquido - h_cono
        # Volumen del cilindro parcialmente lleno
        volumen_cilindro = math.pi * (radio ** 2) * h_cilindro_lleno
        volumen_mm3 = volumen_cono + volumen_cilindro
    # Convertir mm³ a litros (1 litro = 1,000 mm³)
    volumen_litros = volumen_mm3 / 1000
    return round(volumen_litros, 5)
#    return volumen_litros

def guardar_diccionario():
    with open(diccionario, "w") as f:
        json.dump(portapapeles_diccionario, f)

def funcion_de_inicializacion():
    """Inicializa parámetros del sistema desde JSON o entrada manual."""
    global portapapeles_diccionario , ModosDeFuncionamiento , inicializado
    bomba_in_("off")
    bomba_out_("off")
    print("cargando datos del diccionario")
    lcd.clear()
    lcd.move_to(0, 0)
    lcd.putstr("   BIENVENIDO   ")
    print("inicializando")
    sleep(1)  # Mejor: visible por más tiempo
    
    try:
        with open(diccionario, "r") as f:
            portapapeles_diccionario = json.load(f)
            copia_menu = dict(portapapeles_diccionario)
            print("Diccionario cargado:", portapapeles_diccionario)
#            copia_menu = dict(portapapeles_diccionario)
    except :  #FileNotFoundError
        with open(diccionario, "w") as f:
            json.dump(portapapeles_diccionario, f)
            print("Diccionario creado (vacío)")
    
    # Solicitar diámetro tanque
    if portapapeles_diccionario["diametro tanque"] == None :
        entrada_datos_diccionario("diametro tanque", "cm>")
    
    # Solicitar altura fondo cónico
    if portapapeles_diccionario["alt fondo conico"] == None :
        entrada_datos_diccionario("alt fondo conico", "cm>")
    
    # Solicitar altura cilindro
    if portapapeles_diccionario["altura cilindro"] == None :
        entrada_datos_diccionario("altura cilindro", "cm>")
    
    # Solicitar altura sensor
    if portapapeles_diccionario["altura sensor"] == None :
        entrada_datos_diccionario("altura sensor", "cm>")
    
    # Solicitar modo de funcionamiento bomba 1
    if portapapeles_diccionario["modo func. in"] == None :
        portapapeles_diccionario["modo func. in"] = navegacion_menu_opciones(ModosDeFuncionamiento , "modo func. in")
        with open(diccionario, "w") as f:
            json.dump(portapapeles_diccionario, f)
            print("Modo guardado:", portapapeles_diccionario["modo func. in"])
        if portapapeles_diccionario["modo func. in"] == "    Nivel     " :
            entrada_datos_diccionario("nivel para in", "cm>")
            entrada_datos_diccionario("histeresis in", "cm>")
        elif portapapeles_diccionario["modo func. in"] == "pulsos externo" :
            entrada_datos_diccionario("retardo TON in", "seg>")
            entrada_datos_diccionario("retardo TOFF in", "seg>")
            entrada_datos_diccionario("tiempo TP in", "seg>")
            portapapeles_diccionario["log. invert in"] = navegacion_menu_opciones(modos_de_logica , "logica invertida")
            guardar_diccionario()   # <-- nuevo
        elif portapapeles_diccionario["modo func. in"] == " temporizado  " :
            entrada_datos_diccionario("tiempo on in", "seg>")
            entrada_datos_diccionario("tiempo off in", "seg>")
        elif portapapeles_diccionario["modo func. in"] == " deshabilitar " :
            print("bomba 1 deshabilitada")
#        elif portapapeles_diccionario["modo func. in"] == "pulsos externo" :

    # Según el modo, solicitar parámetros adicionales
#    modo_actual = portapapeles_diccionario["modo func. out"]

     # Solicitar modo de funcionamiento bomba 2
    if portapapeles_diccionario["modo func. out"] == None :
        portapapeles_diccionario["modo func. out"] = navegacion_menu_opciones(ModosDeFuncionamiento , "modo func. out")
        with open(diccionario, "w") as f:
            json.dump(portapapeles_diccionario, f)
            print("Modo guardado:", portapapeles_diccionario["modo func. out"])
        if portapapeles_diccionario["modo func. out"] == "    Nivel     " :
            entrada_datos_diccionario("nivel para out", "cm>")
            entrada_datos_diccionario("histeresis out", "cm>")
        elif portapapeles_diccionario["modo func. out"] == "pulsos externo" :
            entrada_datos_diccionario("retardo TON out", "seg>")
            entrada_datos_diccionario("retardo TOFF out", "seg>")
            entrada_datos_diccionario("tiempo TP out", "seg>")
            portapapeles_diccionario["log. invert out"] = navegacion_menu_opciones(modos_de_logica , "logica invertida")
            guardar_diccionario()   # <-- nuevo
        elif portapapeles_diccionario["modo func. out"] == " temporizado  " :
            entrada_datos_diccionario("tiempo on out", "seg>")
            entrada_datos_diccionario("tiempo off out", "seg>")
        elif portapapeles_diccionario["modo func. out"] == " deshabilitar " :
            print("bomba 2 deshabilitada")

    # Según el modo, solicitar parámetros adicionales
#    modo_actual = portapapeles_diccionario["modo de func."]

MenuPrincipal = (" res. tanque  ", " res. bomba in", "res. bomba out", " res. general ", "    salir     ")

CLAVES_TANQUE = ["diametro tanque", "alt fondo conico", "altura cilindro", "altura sensor"]

CLAVES_BOMBA_IN = ["modo func. in", "nivel para in", "histeresis in",
                   "retardo TON in", "retardo TOFF in", "tiempo TP in", "log. invert in",
                   "tiempo on in", "tiempo off in"]

CLAVES_BOMBA_OUT = ["modo func. out", "nivel para out", "histeresis out",
                    "retardo TON out", "retardo TOFF out", "tiempo TP out", "log. invert out",
                    "tiempo on out", "tiempo off out"]

def _reiniciar_con_claves(claves, nombre):
    """Pone en None solo las claves indicadas, guarda y reinicia.
    Al arrancar, funcion_de_inicializacion vuelve a pedir esos datos."""
    for clave in claves:
        portapapeles_diccionario[clave] = None
    guardar_diccionario()
    lcd.clear()
    escribir_en_la_pantalla("Reseteado:", nombre)
    sleep(1)
    machine.reset()





    lcd.clear()
    escribir_en_la_pantalla("Datos OK", "Sistema listo")
    print("Inicialización completa")
    inicializado = True
    sleep(1)

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# INICIAR SECUENCIA
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

if fusible.value() == 0 :
    funcion_de_inicializacion()
else :
    print("fusible abierto, no se puede inicializar")
    lcd.clear()
    lcd.putstr("ERROR: Fusible")
    lcd.move_to(0, 1)
    lcd.putstr("Abierto")




# ─────────────────────────────────────────────
#  Evento compartido: cuando se activa, todo para
# ─────────────────────────────────────────────
stop_event = asyncio.Event()

# ─────────────────────────────────────────────
#  Interrupción del botón
#  micropython.schedule() saca la lógica del
#  contexto de interrupción antes de tocar el evento
# ─────────────────────────────────────────────
def _activar_stop(arg):
    bomba_in_("off")
    bomba_out_("off")
    stop_event.set()

def irq_boton(pin):
    micropython.schedule(_activar_stop, 0)

# Cambiar al pin que corresponda en tu hardware
boton_parada = Pin(15, Pin.IN, Pin.PULL_UP)
#boton_parada.irq(trigger=Pin.IRQ_FALLING, handler=irq_boton)



inicializado = True

# ─────────────────────────────────────────────
#  Tarea 1: se ejecuta cada 500 ms
# ─────────────────────────────────────────────
async def tarea_1():
    tiempo1 = 50 #tiempo en ms para los await asyncio.sleep_ms(tiempo)
#    ciclo = 0
    temp_in_fase  = "on"
    temp_in_inicio = time.ticks_ms()

    estado_de_bomba_in = None    
    t_inicio_on_in = None   # momento en que la entrada pasó a activa
    t_inicio_off_in = None  # momento en que la entrada pasó a inactiva
    armado_in = True

    modo_in_anterior = None


    while True:
        global portapapeles_diccionario , copia_menu

        if portapapeles_diccionario["modo func. in"] == "    Nivel     " :
            if int(datos_variables["nivel actual"]) <= int(portapapeles_diccionario["nivel para in"]) :
                bomba_in_("on")
                while int(datos_variables["nivel actual"]) <= int(portapapeles_diccionario["nivel para in"]) + int(portapapeles_diccionario["histeresis in"]) :
                    bomba_in_("on")
                    await asyncio.sleep_ms(tiempo1)
            elif int(datos_variables["nivel actual"]) >= int(portapapeles_diccionario["nivel para in"]) :
                bomba_in_("off")
            else:
                print("nivel actual = nivel para in, no se cambia estado")
                await asyncio.sleep_ms(tiempo1)


        elif portapapeles_diccionario["modo func. in"] == "pulsos externo" :

            if portapapeles_diccionario["log. invert in"] == " desactivado  " :
                if boton_entrada.value() == 0 :
                    estado_de_bomba_in = "off"
                elif boton_entrada.value() == 1 :
                    estado_de_bomba_in = "on"
            elif portapapeles_diccionario["log. invert in"] == "   activado   " :
                if boton_entrada.value() == 0 :
                    estado_de_bomba_in = "on"
                elif boton_entrada.value() == 1 :
                    estado_de_bomba_in = "off"
            else:
                print("error!!!!!!!!!! en entrada")


            ahora = time.ticks_ms()
            ton_ms = int(portapapeles_diccionario["retardo TON in"]) * 1000
            toff_ms = int(portapapeles_diccionario["retardo TOFF in"]) * 1000
            tp = int(portapapeles_diccionario["tiempo TP in"])

            if estado_de_bomba_in == "on" :
                t_inicio_off_in = None
                if t_inicio_on_in is None :
                    t_inicio_on_in = ahora
                if tp != 0 :
                    if armado_in and t_pulso_in is None and time.ticks_diff(ahora, t_inicio_on_in) >= ton_ms :
                        bomba_in_("on")
                        t_pulso_in = ahora
                    if t_pulso_in is not None and time.ticks_diff(ahora, t_pulso_in) >= tp * 1000 :
                        bomba_in_("off")
                else :
                    if time.ticks_diff(ahora, t_inicio_on_in) >= ton_ms :
                        bomba_in_("on")

            elif estado_de_bomba_in == "off" :
                t_inicio_on_in = None
                if t_inicio_off_in is None :
                    t_inicio_off_in = ahora
                armado_in = True  # la entrada se soltó: el próximo flanco puede disparar otro pulso
                if tp != 0 :
                    if t_pulso_in is None :
                        bomba_in_("off")
                # El retardo TOFF solo aplica si TP es 0
                elif toff_ms > 0 :
                    if time.ticks_diff(ahora, t_inicio_off_in) >= toff_ms :
                        bomba_in_("off")
                else :
                    bomba_in_("off")


        elif portapapeles_diccionario["modo func. in"] == " temporizado  ":
            elapsed = time.ticks_diff(time.ticks_ms(), temp_in_inicio)//1000
            if temp_in_fase == "on":
                bomba_in_("on")
                if elapsed >= int(portapapeles_diccionario["tiempo on in"]):
                    temp_in_fase  = "off"
                    temp_in_inicio = time.ticks_ms()
            else:
                bomba_in_("off")
                if elapsed >= int(portapapeles_diccionario["tiempo off in"]):
                    temp_in_fase  = "on"
                    temp_in_inicio = time.ticks_ms()
#            await asyncio.sleep_ms(tiempo)
        elif portapapeles_diccionario["modo func. in"] == " deshabilitar " :
            bomba_in_("off")
            await asyncio.sleep_ms(tiempo1)
        else :
            print("modo de funcionamiento bomba 1 no reconocido")
        await asyncio.sleep_ms(tiempo1)

async def tarea_2():
    tiempo2 = 50 #tiempo en ms para los await asyncio.sleep_ms(tiempo)
    temp_out_fase  = "on"
    temp_out_inicio = time.ticks_ms()

    estado_de_bomba_out = None
    t_inicio_on_out = None   # momento en que la salida pasó a activa
    t_inicio_off_out = None  # momento en que la salida pasó a inactiva
    armado_out = True

    modo_out_anterior = None

    while True:
        global portapapeles_diccionario , copia_menu
            
        if portapapeles_diccionario["modo func. out"] == "    Nivel     " :
            if int(datos_variables["nivel actual"]) >= int(portapapeles_diccionario["nivel para out"]) :
                bomba_out_("on")
                while int(datos_variables["nivel actual"]) >= int(portapapeles_diccionario["nivel para out"]) + int(portapapeles_diccionario["histeresis out"]) :
                    bomba_out_("on")
                    await asyncio.sleep_ms(tiempo2)
            elif int(datos_variables["nivel actual"]) <= int(portapapeles_diccionario["nivel para out"]) :
                bomba_out_("off")
            else:
                print("nivel actual = nivel para out, no se cambia estado")
                await asyncio.sleep_ms(tiempo2)



        # 2. MODO PULSOS EXTERNO PARA BOMBA OUT (ESTO ES LO QUE FALTABA)
        elif portapapeles_diccionario["modo func. out"] == "pulsos externo" :
            if portapapeles_diccionario["log. invert out"] == " desactivado  " :
                if boton_salida.value() == 0 :
                    estado_de_bomba_out = "off"
                elif boton_salida.value() == 1 :
                    estado_de_bomba_out = "on"
            elif portapapeles_diccionario["log. invert out"] == "   activado   " :
                if boton_salida.value() == 0 :
                    estado_de_bomba_out = "on"
                elif boton_salida.value() == 1 :
                    estado_de_bomba_out = "off"
            else:
                print("error!!!!!!!!!! en salida")


            ahora = time.ticks_ms()
            ton_ms = int(portapapeles_diccionario["retardo TON out"]) * 1000
            toff_ms = int(portapapeles_diccionario["retardo TOFF out"]) * 1000
            tp = int(portapapeles_diccionario["tiempo TP out"])

            if estado_de_bomba_out == "on" :
                t_inicio_off_out = None
                if t_inicio_on_out is None :
                    t_inicio_on_out = ahora
                if tp != 0 :
                    if armado_out and t_pulso_out is None and time.ticks_diff(ahora, t_inicio_on_out) >= ton_ms :
                        t_pulso_out = ahora
                    if t_pulso_out is not None and time.ticks_diff(ahora, t_pulso_out) >= tp * 1000 :
                        bomba_out_("off")
                else :
                    if time.ticks_diff(ahora, t_inicio_on_out) >= ton_ms :
                        bomba_out_("on")

            elif estado_de_bomba_out == "off" :
                t_inicio_on_out = None
                if t_inicio_off_out is None :
                    t_inicio_off_out = ahora
                armado_out = True  # la salida se soltó: el próximo flanco puede disparar otro pulso
                if tp != 0 :
                    if t_pulso_out is None :
                        bomba_out_("off")
                # El retardo TOFF solo aplica si TP es 0
                elif toff_ms > 0 :
                    if time.ticks_diff(ahora, t_inicio_off_out) >= toff_ms :
                        bomba_out_("off")
                else :
                    bomba_out_("off")



        elif portapapeles_diccionario["modo func. out"] == " temporizado  ":
            elapsed = time.ticks_diff(time.ticks_ms(), temp_out_inicio)//1000
            if temp_out_fase == "on":
                bomba_out_("on")
                if elapsed >= int(portapapeles_diccionario["tiempo on out"]):
                    temp_out_fase  = "off"
                    temp_out_inicio = time.ticks_ms()
            else:
                bomba_out_("off")
                if elapsed >= int(portapapeles_diccionario["tiempo off out"]):
                    temp_out_fase  = "on"
                    temp_out_inicio = time.ticks_ms()
    #            await asyncio.sleep_ms(tiempo)
        elif portapapeles_diccionario["modo func. out"] == " deshabilitar " :
            bomba_out_("off")
            await asyncio.sleep_ms(tiempo2)
        else :
            print("modo de funcionamiento bomba 2 no reconocido")
        await asyncio.sleep_ms(tiempo2)


# ─────────────────────────────────────────────
#  Tarea 3: se ejecuta cada 800 ms
# ─────────────────────────────────────────────
async def tarea_3():# resolver problema, se traba al entrar al menú
#    ciclo = 0
    tiempo3 = 300
    estado_monitor = 1
    opcion_seleccionada = ""
    bomba_seleccionada = ""
    while True:
        if estado_monitor == 1:
            litros = "L:"+ str(int(datos_variables["cantidad de litros"]))
            nivel = "cm" + str(int(datos_variables["nivel actual"]))
            espacio_F1 = 16 - len(litros) - len(nivel)
            in_bomba = "in:" + str(datos_variables["estado de bomba in"])
            out_bomba = "out:" + str(datos_variables["estado de bomba out"])
            espacio_F2 = 16 - len(in_bomba) - len(out_bomba)
            escribir_en_la_pantalla(litros + " " * espacio_F1 + nivel, in_bomba + " " * espacio_F2 + out_bomba)
        elif estado_monitor == 0:
            global portapapeles_diccionario , copia_menu
            print("paso 1 !!!!!!!")
            copia_menu = dict(portapapeles_diccionario)
            print("paso 2 !!!!!!!")
            opcion_seleccionada = await navegacion_menu_opciones_asincrono(MenuPrincipal , "      menu      ")
            if opcion_seleccionada == " res. tanque  " :
                _reiniciar_con_claves(CLAVES_TANQUE, "tanque")
            elif opcion_seleccionada == " res. bomba in" :
                _reiniciar_con_claves(CLAVES_BOMBA_IN, "bomba in")
            elif opcion_seleccionada == "res. bomba out":
                _reiniciar_con_claves(CLAVES_BOMBA_OUT, "bomba out")
            elif opcion_seleccionada == " res. general " :
                escribir_en_la_pantalla("Reseteo general", "reiniciando...")
                try:
                    os.remove("diccionario.json")
                    print("Archivo eliminado correctamente")
                except OSError:
                    print("El archivo no existe o no se pudo eliminar")
                machine.reset()
            elif opcion_seleccionada == "    salir     " :
                portapapeles_diccionario = dict(copia_menu)
                with open(diccionario, "w") as f:
                    json.dump(portapapeles_diccionario, f)
                print("Diccionario cargado:", portapapeles_diccionario)
                print("menu:", copia_menu)
                estado_monitor = 1

            else :
                print("opción no reconocida:", opcion_seleccionada)

        F1.value(0), F2.value(0), F3.value(0), F4.value(1)
        if C4.value() == 1 :
                await asyncio.sleep_ms(tiempo3)
                estado_monitor = 0

        await asyncio.sleep_ms(800)



async def tarea_4():
    while True:
        N_muetras = 5
        T_muestras = 200 #ms
        distancia_detectada = 0
        while True:
            distancia_detectada = 0
            for i in range(N_muetras):
                await asyncio.sleep_ms(T_muestras)
                distancia_detectada += ultrasonico.distance_cm()
            distancia_detectada /= N_muetras
            datos_variables["cantidad de litros"] = calcular_litros_tanque(distancia_detectada, portapapeles_diccionario)
            datos_variables["nivel actual"] = 72 - distancia_detectada
            print("nivel actual:", datos_variables["nivel actual"], "L")
            print(ultrasonico.distance_cm())
        await asyncio.sleep_ms(1500 - T_muestras * N_muetras)  # Ajusta según la frecuencia de muestreo deseada


# ─────────────────────────────────────────────
#  Corrutina principal
# ─────────────────────────────────────────────
async def main():
    print("Sistema iniciado. Presiona el botón para detener.")
    inicializado = True
    t1 = asyncio.create_task(tarea_1())
    t2 = asyncio.create_task(tarea_2())
    t3 = asyncio.create_task(tarea_3())
    t4 = asyncio.create_task(tarea_4())

    # Bloquea aquí (sin consumir CPU) hasta que la IRQ active el evento
    await stop_event.wait()

    print("\n¡Botón presionado! Cancelando tareas...")
    t1.cancel()
    t2.cancel()
    t3.cancel()
    t4.cancel()

    # Pequeña pausa para que el scheduler procese las cancelaciones
    await asyncio.sleep_ms(50)

    print("Programa finalizado limpiamente.")


asyncio.run(main())

print("programa finalizado")



#arreglar error que salta al finalizar el programa
#hola

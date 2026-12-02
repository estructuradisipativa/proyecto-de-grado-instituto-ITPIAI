from time import sleep
from machine import I2C, Pin
import utime
from lcd_api import LcdApi

DEFAULT_I2C_ADDR = 0x27

MASK_RS = 0x01
MASK_RW = 0x02
MASK_E = 0x04
SHIFT_BACKLIGHT = 3
SHIFT_DATA = 4

class I2cLcd(LcdApi):
    """Implements a HD44780 character LCD connected via PCF8574 on I2C."""
# Inicializa el objeto I2cLcd, configurando la comunicación I2C con la dirección I2C proporcionada y
# el número de líneas y columnas de la pantalla LCD.
    def __init__(self, i2c, i2c_addr, num_lines, num_columns):
        self.i2c = i2c  # Guarda directamente el objeto I2C
        self.i2c_addr = i2c_addr
        self.i2c.writeto(self.i2c_addr, b'\x00')  # Inicializa el dispositivo
        sleep(0.020)  # Allow LCD time to powerup
        # Send reset 3 times
        self.hal_write_init_nibble(self.LCD_FUNCTION_RESET)
        sleep(0.005)  # need to delay at least 4.1 msec
        self.hal_write_init_nibble(self.LCD_FUNCTION_RESET)
        sleep(0.001)
        self.hal_write_init_nibble(self.LCD_FUNCTION_RESET)
        sleep(0.001)
        # Put LCD into 4 bit mode
        self.hal_write_init_nibble(self.LCD_FUNCTION)
        sleep(0.001)
        LcdApi.__init__(self, num_lines, num_columns)
        cmd = self.LCD_FUNCTION
        if num_lines > 1:
            cmd |= self.LCD_FUNCTION_2LINES
        self.hal_write_command(cmd)
# Escribe un "nibble" (los 4 bits más significativos de un byte) en la pantalla LCD.
    def hal_write_init_nibble(self, nibble):
        byte = ((nibble >> 4) & 0x0f) << SHIFT_DATA
        self.i2c.writeto(self.i2c_addr, bytearray([byte | MASK_E]))
        self.i2c.writeto(self.i2c_addr, bytearray([byte]))
# Enciende la retroiluminación de la pantalla LCD.
    def hal_backlight_on(self):
        self.i2c.writeto(self.i2c_addr, bytearray([1 << SHIFT_BACKLIGHT]))
# Apaga la retroiluminación de la pantalla LCD.
    def hal_backlight_off(self):
        self.i2c.writeto(self.i2c_addr, bytearray([0]))
# Pausa la ejecución por un tiempo específico en microsegundos.
    def hal_sleep_us(self, usecs):
        utime.sleep_us(usecs)
# Envía un comando a la pantalla LCD.
    def hal_write_command(self, cmd):
        byte = ((self.backlight << SHIFT_BACKLIGHT) | (((cmd >> 4) & 0x0f) << SHIFT_DATA))
        self.i2c.writeto(self.i2c_addr, bytearray([byte | MASK_E]))
        self.i2c.writeto(self.i2c_addr, bytearray([byte]))
        byte = ((self.backlight << SHIFT_BACKLIGHT) | ((cmd & 0x0f) << SHIFT_DATA))
        self.i2c.writeto(self.i2c_addr, bytearray([byte | MASK_E]))
        self.i2c.writeto(self.i2c_addr, bytearray([byte]))
        if cmd <= 3:
            utime.sleep(0.005)
# Envía datos (como un carácter) a la pantalla LCD. data debe ser un número que represente un caracter
    def hal_write_data(self, data):
        byte = (MASK_RS | (self.backlight << SHIFT_BACKLIGHT) | (((data >> 4) & 0x0f) << SHIFT_DATA))
        self.i2c.writeto(self.i2c_addr, bytearray([byte | MASK_E]))
        self.i2c.writeto(self.i2c_addr, bytearray([byte]))
        byte = (MASK_RS | (self.backlight << SHIFT_BACKLIGHT) | ((data & 0x0f) << SHIFT_DATA))
        self.i2c.writeto(self.i2c_addr, bytearray([byte | MASK_E]))
        self.i2c.writeto(self.i2c_addr, bytearray([byte]))
# Comando para desplazar el texto a la izquierda
    def shift_left(self):
        self.hal_write_command(0x18)

# 313 Box P5 (D-Hack kit board) pin map. Copied from 313-box-breadboard/firmware/pins_pocket.py, which is checked
# against the PCB netlist (pcb/design.py) by pocket/check_pins.py. Change pins there first, then copy here.
# P5: the 16 pads are on the board as a 4 x 4 matrix with a 1N4148WS diode per pad, so any chord works, no ghosting.
import board

# 16 pads, 4 rows x 4 columns, numbered row-major: PAD1-4 top row left to right ... PAD13-16 bottom row.
# Diode anodes are on the COLUMNS, cathodes on the rows (keypad.KeyMatrix default columns_to_anodes=True; the RP2350
# has no working internal pull-downs, so don't flip it). key_number = row * 4 + column.
MATRIX_ROWS = (board.GP8, board.GP4, board.GP14, board.GP10)
MATRIX_COLS = (board.GP18, board.GP11, board.GP12, board.GP13)
PAD_COLS = 4
LEFT_PADS = tuple(r * 4 + c for r in range(4) for c in (0, 1))    # thumb halves (pad index), for the roll-off rule
RIGHT_PADS = tuple(r * 4 + c for r in range(4) for c in (2, 3))

# Face keys: latching modes (tap in, tap out). Shoulder keys: held with the index fingers.
FN_KEYS = {"SOUND": board.GP19, "PATTERN": board.GP17, "TEMPO": board.GP16,
           "STEP": board.GP9, "MUTE": board.GP7, "PLAY": board.GP15}
SHOULDER = {"SHIFT": board.GP1, "LIVE": board.GP0}

KNOBS = (board.GP26, board.GP27, board.GP28)       # TONE, DECAY, FX
SDA, SCL = board.GP2, board.GP3                    # one I2C bus, also on the STEMMA QT sockets
I2C_BUILT_IN = {"OLED": 0x3C, "APDS9960": 0x39, "LSM6DSOX": 0x6A}   # gesture/light/colour, accel+gyro
I2C_ADDONS = {"MPR121": 0x5A, "VL53L0X": 0x29, "BME280": 0x77, "PN532": 0x24, "GAMEPAD": 0x50, "MAX30102": 0x57}
PDM_CLK, PDM_DATA = board.GP5, board.GP6               # PDM microphone (Adafruit 3492), front socket
I2S_BCK, I2S_LRCK, I2S_DIN = board.GP20, board.GP21, board.GP22

# Power sensing comes from the MCU board itself, no extra parts. Board: Waveshare RP2350-Plus (USB-C, Pico 2 pinout,
# CircuitPython build "waveshare_rp2350_plus"). The same names exist on a Pico 2 W, so this file runs on either.
VBUS_SENSE = board.VBUS_SENSE                      # RP2350-Plus: GP24 (Pico 2 W: wireless-chip pin 2). True on USB
VOLTAGE_MONITOR = board.VOLTAGE_MONITOR            # GP29, battery gauge (VSYS / 3 on a Pico; bench-check the RP2350-Plus)
ADC_REF_V = 3.11                                   # ADC reference: 3V3 through the Pico's 200 ohm VREF filter, loaded by 3 x 10k pots
BATTERY_VOLUME_CAP = 0.5                           # volume ceiling while VBUS_SENSE is False
ROLL_OFF_S = 0.025                                 # ignore a neighbour pad in the same thumb half within 25 ms

# 313 Studio engine additions
OLED_DRIVER = "SH1106"     # OPEN: check the 1.3 in module's chip; set "SSD1306" if it isn't an SH1106
RECOVERY_KEY = "MUTE"      # held at power-on: boot.py leaves the USB drive visible (boot.py hard-codes GP7)
# Sound out. "i2s": the PCM5102A DAC in J2 (normal). "pwm": no DAC plugged in; the engine plays PWM audio on
# PWM_AUDIO (the DIN pin of the empty J2 socket). Run one jumper from J2 DIN to J3 L (and R) for the headphone
# jack. Bench use only: rougher than the DAC, and the amp in J4 is still needed for the speaker.
AUDIO_OUT = "i2s"
PWM_AUDIO = I2S_DIN

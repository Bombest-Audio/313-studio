# What's built into the box

A **module** is a named toolbox of code. `time` has clock tools. `synthio` makes sounds. `board` knows the pin names.

Python only loads a module when you ask for it. You ask with `import`. Until then, the name means nothing.
That is why typing `io` at the `>>>` prompt gave a `NameError`. Python had never heard of `io` yet. Import it first:

```python
>>> import io
>>> dir(io)
```

`dir(name)` lists everything inside a module. Try it on any module in this page. Some modules have parts inside
them, joined with a dot, like `ulab.numpy`. Import those the same way: `import ulab.numpy`.

To list every module built into the box, type this at the `>>>` prompt:

```python
>>> help("modules")
```

That list only shows what is built into CircuitPython. Libraries in the `lib` folder on the drive are not in it.
They are covered in the last section of this page.

The column "On the 313 Box" says one of three things:

- **used by the engine**: the 313 engine in `CIRCUITPY/lib/box` imports it (or a library the engine loads does).
- **useful for teams**: the engine doesn't need it, but it is handy in lessons or your own code.
- **not used here**: the box doesn't use it, often because the box doesn't have that hardware.

Modules whose names start with `_` are internal. Other libraries build on them. You rarely import them yourself.

The full official reference for every module is here:
https://docs.circuitpython.org/en/latest/shared-bindings/index.html

## Sound

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `synthio` | Makes sounds from waveforms and notes, like a small synthesizer. | used by the engine: every drum sound |
| `audiomixer` | Mixes several sound sources into one output. | used by the engine: synth plus clips |
| `audiobusio` | Sends sound out to a DAC chip over I2S, and records from a PDM microphone. | used by the engine: speaker and mic |
| `audiocore` | Holds sound samples and plays WAV files. | used by the engine: recorded clips |
| `audiodelays` | Adds delay effects such as echo. | used by the engine: the FX knob's echo |
| `audiofilters` | Adds filter and distortion effects. | used by the engine: drive and lo-fi |
| `audiopwmio` | Plays sound by flickering one pin very fast (PWM). | used by the engine: only on a bench board with no DAC |
| `audiofreeverb` | Adds a reverb effect, the sound of a big room. | useful for teams: lessons can add it to their own sound chain |
| `audiomp3` | Plays MP3 sound files. | useful for teams: the engine plays WAV only |
| `audiospeed` | Plays a sound faster or slower, which also shifts its pitch. | useful for teams: not in the engine |
| `audiofilewriter` | Records any sound source into a WAV file. | useful for teams: not in the engine |
| `audioi2sin` | Records from an I2S digital microphone. | not used here: the box mic is PDM, not I2S |

## Screen and drawing

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `displayio` | Builds what the screen shows from groups, bitmaps and tiles. | used by the engine: everything on the OLED |
| `i2cdisplaybus` | Talks to a screen over the I2C bus. | used by the engine: the OLED is on I2C |
| `busdisplay` | Runs a screen that has its own memory, over a bus. | used by the engine, through the screen library |
| `fourwire` | Talks to a screen over SPI, using four wires. | used by the engine only as an import: the SH1106 library loads it, but the OLED uses I2C |
| `terminalio` | Gives a built-in font and shows text in a grid. | used by the engine: the screen font |
| `fontio` | Holds the basic font data that text labels use. | used by the engine, behind the screen font |
| `vectorio` | Draws simple shapes like circles, rectangles and polygons. | useful for teams: drawing on the screen |
| `bitmaptools` | Draws lines, fills areas and copies parts of bitmaps. | useful for teams: drawing on the screen |
| `bitmapfilter` | Runs image filters over a bitmap, such as blur or sharpen. | not used here: made for color images |
| `tilepalettemapper` | Lets each tile in a grid use its own colors from the same bitmap. | not used here: the screen has one color |
| `gifio` | Reads GIF images, including animated ones. | not used here |
| `jpegio` | Decodes JPEG photos into bitmaps. | not used here |
| `qrio` | Finds and reads QR codes in an image. | not used here: needs a camera image |
| `lvfontio` | Loads font files made for LVGL, another graphics library. | not used here |

## Pins, buttons and knobs

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `board` | Gives names for this board's pins, like `board.GP7`. | used by the engine: `pins.py` and `boot.py` |
| `digitalio` | Reads a pin as on or off, or sets it on or off. | used by the engine: the MUTE check in `boot.py`, USB power sense |
| `analogio` | Reads a voltage on a pin as a number. | used by the engine: the three knobs |
| `keypad` | Scans buttons and button grids in the background and reports presses. | used by the engine: the 16 pads and the keys |
| `keypad_demux` | Scans a button grid wired through a decoder chip, to save pins. | not used here: the pads are wired straight to pins |
| `analogbufio` | Reads many voltage samples fast into a buffer. | not used here |
| `rotaryio` | Reads a rotary encoder, a knob that turns forever. | not used here: the knobs are plain pots |
| `touchio` | Senses a finger touching a pin or a metal pad. | not used here: needs an extra resistor on the pin |
| `countio` | Counts how many times a pin flips. | not used here |
| `pulseio` | Reads and sends timed pulses, like infrared remote signals. | not used here |
| `pwmio` | Switches a pin on and off very fast, to dim LEDs or drive buzzers and servos. | not used here |

## Buses and talking to parts

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `busio` | Talks to other chips over I2C, SPI or UART. | used by the engine: the I2C bus for screen and sensors |
| `adafruit_bus_device` | Shares one bus safely between several parts. | used by the engine, through the sensor libraries |
| `adafruit_bus_device.i2c_device` | Talks to one part on an I2C bus. | used by the engine, through the sensor libraries |
| `adafruit_bus_device.spi_device` | Talks to one part on an SPI bus. | not used here: nothing on the box uses SPI |
| `bitbangio` | Does I2C or SPI in software, on any pins. | not used here |
| `i2ctarget` | Lets the box act as a part on an I2C bus that another board controls. | not used here |
| `onewireio` | Talks to parts on a one-wire bus, such as some temperature sensors. | not used here |
| `rp2pio` | Programs the chip's PIO blocks, small helpers that run their own pin code. | not used here: advanced |

## Timing and the chip itself

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `time` | Reads the clock, so code can act when enough time has passed. | used by the engine: the beat clock |
| `supervisor` | Controls how CircuitPython runs, like the USB name and serial input. | used by the engine: `boot.py` and the live link |
| `microcontroller` | Gives chip facts like speed and temperature, and can restart the chip. | useful for teams: lesson 00 uses it |
| `gc` | Frees unused memory and reports how much is left. | useful for teams: lesson 00 uses it |
| `rtc` | Sets and reads the date and time of day. | not used here: the time of day resets at power-off |
| `watchdog` | Restarts the chip if your code freezes. | not used here |
| `nvm` | Keeps a few bytes that survive power-off. | not used here |
| `memorymap` | Reads and writes the chip's raw memory and hardware registers. | not used here: wrong writes can lock up the box |

## Files, storage and data

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `os` | Lists, renames and removes files and folders. | used by the engine: saving `project.json` and sounds |
| `storage` | Controls the CIRCUITPY drive, such as hiding it or making it writable. | used by the engine: `boot.py` |
| `json` | Turns text in JSON format into Python data, and back. | used by the engine: `project.json` and the live link |
| `struct` | Packs numbers into bytes, and unpacks them. | used by the engine: the microphone code |
| `array` | Stores long lists of numbers in less memory. | used by the engine: sound tables and mic samples |
| `io` | Makes file-like objects that live in memory, like `StringIO`. | not used here: this is the `NameError` example above |
| `binascii` | Converts bytes to hex or base64 text, and back. | not used here |
| `zlib` | Unpacks compressed data. | not used here |
| `msgpack` | Packs Python data into short bytes, like a smaller JSON. | not used here |
| `hashlib` | Makes a fingerprint (hash) of data, like SHA-256. | not used here |
| `aesio` | Encrypts and decrypts data with AES. | not used here |

## USB

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `usb_midi` | Sends and receives MIDI notes over the USB cable. | used by the engine: `box.midi` |
| `usb_cdc` | Sets up the USB serial ports. | not used here: the default serial port is enough |
| `usb_hid` | Makes the box act like a USB keyboard, mouse or gamepad. | not used here |
| `usb_audio` | Makes the box show up on the computer as a USB microphone or speaker. | not used here: marked experimental |
| `usb_video` | Makes the box show up on the computer as a camera that streams pictures you draw. | not used here: marked experimental |
| `usb_host` | Sets up a USB port on two pins, so you can plug other USB devices into the box. | not used here: the box has no such port |
| `usb` | Talks to USB devices plugged into a host port. | not used here: needs `usb_host` |
| `usb.core` | Finds plugged-in USB devices and sends them data. | not used here: needs `usb_host` |
| `usb.util` | Helper functions for `usb.core`. | not used here: needs `usb_host` |

## Maths (ulab)

`ulab` is a small version of the numpy and scipy maths libraries. It works on whole arrays of numbers at once,
which is much faster than a `for` loop.

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `ulab` | Holds the fast-maths parts listed below. | used by the engine, through `ulab.numpy` |
| `ulab.numpy` | Fast arrays of numbers and maths on whole arrays. | used by the engine: the waveform tables |
| `ulab.numpy.fft` | Splits a sound into its frequencies (FFT). | useful for teams: a spectrum on the screen |
| `ulab.numpy.linalg` | Matrix maths, like inverse and determinant. | not used here |
| `ulab.scipy` | Holds the science-maths parts listed below. | not used here |
| `ulab.scipy.linalg` | Solves sets of equations stored as matrices. | not used here |
| `ulab.scipy.optimize` | Finds where a function is zero or smallest. | not used here |
| `ulab.scipy.special` | Special maths functions, like the gamma function. | not used here |
| `ulab.scipy.signal` | Runs a filter over a signal, such as a sound. | not used here |
| `ulab.utils` | Turns raw buffers into arrays, and makes spectrograms. | not used here |
| `math` | Everyday maths: `sin`, `sqrt`, `pi` and friends. | used by the engine: building waveforms |
| `random` | Picks random numbers and choices. | used by the engine: noise and random beats |

## Python language basics

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `builtins` | Holds what is always there, like `print()`, `len()` and `range()`. | used by the engine, like every program |
| `sys` | Facts about Python itself, plus the serial input and loaded modules. | used by the engine: live link and reloading `my_box.py` |
| `traceback` | Prints where an error happened, line by line. | used by the engine: friendly errors from team code |
| `micropython` | Tools for the Python engine itself, such as `const()` for fixed numbers. | used by the engine, through the sensor libraries |
| `collections` | Extra list and dictionary types, like `namedtuple` and `deque`. | useful for teams |
| `re` | Finds patterns in text, such as every number in a line (regular expressions). | not used here |
| `errno` | Names for error numbers, like `ENOENT` for "file not found". | not used here |
| `select` | Waits until a stream, like the serial input, has data. | not used here: the engine checks `supervisor` instead |
| `atexit` | Runs a function of yours when the program ends. | not used here |
| `warnings` | Prints a warning without stopping the program. | not used here |
| `codeop` | Checks whether a piece of typed code is complete yet. | not used here |
| `getpass` | Reads typed text without showing it, for passwords. | not used here |
| `locale` | Tells you which language this CircuitPython build uses. | not used here |
| `__future__` | Lets a line like `from __future__ import annotations` load without an error. | not used here |
| `__main__` | The module your top-level code runs in, like `code.py` or the `>>>` prompt. | not used here |
| `_asyncio` | Internal. The fast core under the asyncio library, for running tasks side by side. | not used here: the engine rules forbid asyncio |

## Specialist hardware this box doesn't have

These are built into the firmware, but they need parts the 313 Box doesn't have.

| Module | What it does | On the 313 Box |
|--------|--------------|----------------|
| `_bleio` | Internal. The low-level part of Bluetooth Low Energy. | not used here: the box has no radio |
| `_eve` | Internal. Low-level commands for EVE graphics chips. | not used here: no EVE screen |
| `_pixelmap` | Internal. A fast way to address groups of LEDs in a strip or grid. | not used here: no LED strips |
| `adafruit_pixelbuf` | Holds the colors for a strip of color LEDs like neopixels. | not used here: no LED strips |
| `neopixel_write` | Sends colors to neopixel LEDs at the lowest level. | not used here: no LED strips |
| `rainbowio` | Turns a number from 0 to 255 into a rainbow color. | not used here: only useful with color LEDs |
| `picodvi` | Sends video out to a monitor using DVI. | not used here: no video port |
| `framebufferio` | Runs screens where the board keeps the whole picture in memory. | not used here |
| `rgbmatrix` | Drives big panels of color LEDs. | not used here |
| `sharpdisplay` | Drives low-power memory LCD screens. | not used here |
| `epaperdisplay` | Drives e-paper screens, the kind e-readers use. | not used here |
| `paralleldisplaybus` | Talks to a screen over 8 or more data wires at once. | not used here |
| `imagecapture` | Grabs pictures from a camera wired to many pins at once. | not used here: no camera |
| `sdcardio` | Reads and writes an SD card. | not used here: no SD card slot |
| `floppyio` | Reads old floppy disks from a floppy drive. | not used here |
| `wiznet` | Not on the official docs site. Its source code shows one class, `PIO_SPI`, an SPI bus built on the chip's PIO, for wired network chips. The docs say nothing more, so treat this as unconfirmed. | not used here: no network chip |
| `bitops` | Reshuffles bits across bytes, to send pixel data out on several pins at once. | not used here |

## Libraries in the `lib` folder

These are not built in. They are files in `CIRCUITPY/lib`, so `help("modules")` doesn't list them.

| Library | What it does | On the 313 Box |
|---------|--------------|----------------|
| `box` | The 313 engine, plus the box API that `my_box.py` uses. See `docs/box-api.md`. | used by the engine: this is the engine |
| `adafruit_display_text` | Shows text on a `displayio` screen as labels. | used by the engine: all screen text |
| `adafruit_displayio_sh1106` | Driver for OLED screens with the SH1106 chip. | used by the engine: the default screen driver |
| `adafruit_displayio_ssd1306` | Driver for OLED screens with the SSD1306 chip. | used by the engine if `pins.py` sets `OLED_DRIVER = "SSD1306"` |
| `adafruit_lsm6ds` | Driver for the motion sensor (accelerometer and gyro). | used by the engine: tilt and shake |
| `adafruit_apds9960` | Driver for the hand sensor (distance, light, color and swipes). | used by the engine: `box.hand` and swipes |
| `adafruit_register` | Helpers that read and write a sensor chip's settings. | used by the engine, through the motion sensor library |
| `adafruit_bus_device` | A copy of the built-in module of the same name. See "Buses and talking to parts". | used by the engine, through the sensor libraries |

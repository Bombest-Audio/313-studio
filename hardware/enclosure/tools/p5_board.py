"""P5 board (313box_p5) geometry for the enclosure tools, in the Gerbers' own frame.

Units mm. X right, Y up (Y is negative on this board: the top edge, with the knobs, is y = -50).
z = 0 is the board's top face; the board is 1.6 mm thick.

Sources (all from the board as ordered, KiCad 9.0.9 export of 2026-10-27):
  - outline, SENSE cutout: 313box_p5-Edge_Cuts.gm1
  - screw holes: 313box_p5-NPTH.drl, 3.2 mm tool
  - switches, pots, LED, sockets: 313box_p5-PTH.drl hole groups, cross-checked against
    313box_p5_jlc_cpl_v5.csv (part centres) and the front silkscreen (313box_p5_front_1to1.pdf).
Heights of parts above the board come from their datasheets (see each constant). The OLED module
sizes are from the common 35.4 x 33.5 mm 1.3" SH1106 I2C module; clones vary, so the fit coupon
checks them before the full print.

The bottom shell (p5-shell/313box_p5_shell*.stl) is this outline grown by 1.8 mm: measured, its rim
matches board.buffer(1.8) to within 0.06 mm on average. In shell-STL coordinates a board point is at
(x + 13, y + 231).
"""

# Board outline, counter-clockwise (Edge_Cuts). Gamepad shape: 130 x 106 mm with a 54 x 22 mm notch
# between the handles at the bottom.
OUTLINE = [
    (50, -60), (50, -142), (50.082, -143.929), (50.327, -145.714), (50.735, -147.357), (51.306, -148.857),
    (52.041, -150.214), (52.939, -151.429), (54, -152.5), (55.224, -153.429), (56.612, -154.214),
    (58.163, -154.857), (59.878, -155.357), (61.755, -155.714), (63.796, -155.929), (66, -156),
    (68.5, -155.888), (70.857, -155.551), (73.071, -154.99), (75.143, -154.204), (77.071, -153.194),
    (78.857, -151.959), (80.5, -150.5), (82, -148.816), (83.357, -146.908), (84.571, -144.776),
    (85.643, -142.418), (86.571, -139.837), (87.357, -137.031), (88, -134), (142, -134),
    (142.643, -137.031), (143.429, -139.837), (144.357, -142.418), (145.429, -144.776), (146.643, -146.908),
    (148, -148.816), (149.5, -150.5), (151.143, -151.959), (152.929, -153.194), (154.857, -154.204),
    (156.929, -154.99), (159.143, -155.551), (161.5, -155.888), (164, -156), (166.204, -155.929),
    (168.245, -155.714), (170.122, -155.357), (171.837, -154.857), (173.388, -154.214), (174.776, -153.429),
    (176, -152.5), (177.061, -151.429), (177.959, -150.214), (178.694, -148.857), (179.265, -147.357),
    (179.673, -145.714), (179.918, -143.929), (180, -142), (180, -60), (179.949, -58.622),
    (179.796, -57.347), (179.541, -56.173), (179.184, -55.102), (178.724, -54.133), (178.163, -53.265),
    (177.5, -52.5), (176.735, -51.837), (175.867, -51.276), (174.898, -50.816), (173.827, -50.459),
    (172.653, -50.204), (171.378, -50.051), (170, -50), (60, -50), (58.622, -50.051), (57.347, -50.204),
    (56.173, -50.459), (55.102, -50.816), (54.133, -51.276), (53.265, -51.837), (52.5, -52.5),
    (51.837, -53.265), (51.276, -54.133), (50.816, -55.102), (50.459, -56.173), (50.204, -57.347),
    (50.051, -58.622),
]
SHELL_GROW = 1.8  # bottom shell outer wall = outline grown by this much
TOP_Y = -50.0  # top edge (knobs, SHIFT/LIVE)

# Hand-sensor window cut through the board (silkscreen "SENSE"), x0, x1, y0, y1.
SENSE_CUTOUT = (159.0, 171.0, -67.0, -60.0)

# M3 screw holes (3.2 mm NPTH). The bottom shell has a 7.2 mm boss under each one with a 2.49 mm
# pilot hole 9 mm deep (thread-forming M3).
SCREWS = [(55.0, -72.0), (84.0, -126.0), (146.0, -126.0), (175.0, -77.5)]

# 6 x 6 mm tact switches, SHOU HAN TS665CJ: 5.0 mm tall to the top of the round plunger.
SWITCH_TOP = 5.0
# 16 pads SW1..SW16, 10 mm apart in x and 8 mm in y. Pad 1 (n = 0) is bottom-left.
PAD_X = (100.0, 110.0, 120.0, 130.0)
PAD_Y = (-105.0, -113.0, -121.0, -129.0)
PADS = [(x, y) for y in PAD_Y for x in PAD_X]
# Face keys, top to bottom: SOUND, PATTERN, TEMPO (SW17-19) and STEP, MUTE, PLAY (SW20-22).
FACE_KEYS = {
    "SOUND": (84.0, -90.0), "PATTERN": (84.0, -102.0), "TEMPO": (84.0, -114.0),
    "STEP": (146.0, -90.0), "MUTE": (146.0, -102.0), "PLAY": (146.0, -114.0),
}

# Shoulder switches SW23/SW24, hand-fitted: a 6 x 6 x 5 mm tact switch in a right-angle bracket (uxcell
# "Right Angle Tactile Tact Push Button Switch 6 x 6mm x 5mm", 3 mm button), centred between the front pins.
# Sizes from the P5 assembly model (313box_p5_assembly.blend, the switch in front_01), which match that part:
# bracket 7.4 mm wide, 7.0 mm tall, its front face at y -50.05; round button 3.0 mm across, centred 3.5 mm
# above the board, its tip at y -49.55 (0.45 mm past the board edge).
SHOULDERS = {"SHIFT": 71.0, "LIVE": 159.0}
SHOULDER_BODY = (7.4, -56.75, -50.05, 7.0)  # width, back y, front y, height
SHOULDER_BUTTON = (3.0, 3.5, -49.55)  # diameter, centre height, tip y

# Pots RV1-RV3, Bourns PTV09A-4020F-B103: horizontal/rear mount, bushingless, 20 mm F-type shaft
# (6.0 mm round with a flat, 4.5 mm across the flat). Shaft axis = midpoint of the two 2.2 mm legs,
# 7.0 mm from the pin row (datasheet "7.0"). Body about 6.8 mm deep.
KNOBS = {"TONE": (66.0, -66.0), "DECAY": (83.0, -66.0), "FX": (147.0, -66.0)}
POT_BODY_TOP = 7.0
SHAFT_D = 6.0
SHAFT_FLAT = 4.5

# Power LED D2, 3 mm, legs at (163.73, -76) and (166.27, -76).
LED = (165.0, -76.0)

# OLED: 1x4 socket J1 (8.5 mm female header), pins at x 111.19..118.81, y -55.5. The module's 4 pins
# run along its top edge. Common 1.3" SH1106 I2C module: PCB 35.4 x 33.5 x 1.6 mm, glass 34.5 x 23 x 1.4 mm,
# active area 29.42 x 14.70 mm, viewing area 31.42 x 16.70 mm.
OLED_PIN_ROW = (115.0, -55.5)
OLED_PIN_TO_TOP = 1.8  # module top edge is this far above the pin row
OLED_PCB = (35.4, 33.5)
OLED_PCB_BOTTOM = 8.5 + 2.54  # socket height + header plastic
OLED_PCB_T = 1.6
OLED_GLASS_T = 1.4
OLED_ACTIVE = (29.42, 14.70)
OLED_ACTIVE_FROM_TOP = 15.0  # module top edge to the centre of the active area

# Solder tails on the board's top face under the screen: the Pico sockets (U1A/U1B, two columns of 1.0 mm
# holes, 2.54 mm pitch) and the amp header J4 (x 129, y -71.92 .. -82.08). Tails stand about 1.5 mm proud.
PICO_PIN_X = (106.11, 123.89)
J4_LOWEST_PIN_Y = -82.08

# Speaker: the DWEII 3 W 8 ohm cavity speaker with a JST-PH2.0 lead (Amazon B0B4D1BN4F), face down on the bottom
# shell's floor over its grille (19 x 2.6 mm holes centred under it). The listing gives 44 x 28 x 15 mm: a 28 mm
# square body, 44 mm across its two mounting ears, 15 mm from the face to the back. Ear hole spacing isn't listed.
SPEAKER_C = (115.0, -117.0)
SPEAKER_BODY = 28.0  # square
SPEAKER_EARS = 44.0  # across the ears, which run along x
SPEAKER_EAR_W = 9.0  # ear width (y), generous
SPEAKER_H = 15.0

# Mic socket J6 (1x5 female header, 8.5 mm) on top; not fitted on the event boxes.
MIC_SOCKET = (162.0, -90.0)

# Troubleshooting

Try these in order. If nothing works, use the virtual box. Keep the latest project by saving and exporting it while the real box still responds. Changes made only on the box may be lost.

## Connecting

| You see | Do this |
| --- | --- |
| 313 Box is not in Chrome's list | Swap the cable, because some only charge. Close other 313 Studio tabs. Try another USB port |
| The list never opens, or says blocked | The Chromebook's admin blocks USB for the site. See [Chromebook setup](https://github.com/Bombest-Audio/313-studio/blob/main/docs/chromebook-setup.md) |
| **Save to box** is grey | Wait 30 seconds. Reload the page and connect again |
| It says another team's work | Return the box to its team. Only press **Save to box** on an assigned spare after the previous team has exported its work |
| This box needs an update | The firmware is old. [Flash it](Flash-a-box) |

## Sound

| You hear | Do this |
| --- | --- |
| Nothing | Turn up knob 3. On the **Box** page, check Volume. Plug in headphones |
| Nothing, on a box you just built | Check the [DAC jumper wire](https://github.com/Bombest-Audio/313-studio/blob/main/hardware/assembly.md) |
| One ear only, or crackling | Push the headphone plug all the way in |
| Two pads, but only one plays | Roll them, or use both thumbs. Two pads side by side under one thumb count as one |

## Pads, knobs and screen

| You see | Do this |
| --- | --- |
| A knob does nothing | Turn it all the way down, then all the way up |
| Pads do odd things | Look for a word like STEP or MUTE on the screen, and tap that key |
| LOCKED on the screen | Untick **Demo lock** on the **Box** page and press **Save to box** |
| The screen is dark | Wait 10 seconds. Try another cable. If the pads still play, keep going: the app shows the screen |

## Code

| You see | Do this |
| --- | --- |
| ERR on the screen | Open **Code** and read the line it names. Press **Back to last working**, then **Run on box** |
| Your code got stuck | Same. If the box is still frozen, pull the cable, count to three, plug it in and connect again |

## Flashing

| You see | Do this |
| --- | --- |
| No drive when you hold BOOTSEL | It's almost always the cable. Use one that carries data, with no hub |
| The CIRCUITPY drive is gone | That's normal. Hold **MUTE** while you plug in to see it |
| A drive called RPI-RP2 | That board has the older RP2040 chip and can't run this firmware |

A box that smells or feels hot: unplug it and set it aside.

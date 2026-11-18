# Box render

`box3d.py` builds the 313 Box front in Blender: the 3D-printed face plate (PCB outline plus 1.8 mm, pockets cut for each part) and the real parts. It renders them as separate layers for the Play panel picture.

Needs Blender 5.x (tested on 5.0.1) and the DIN Condensed Bold font that ships with macOS.

```sh
blender -b -P tools/box-render/box3d.py -- base base.png
blender -b -P tools/box-render/box3d.py -- pad pad.png
blender -b -P tools/box-render/box3d.py -- key key.png
blender -b -P tools/box-render/box3d.py -- shoulder shoulder.png
blender -b -P tools/box-render/box3d.py -- knob knob.png
```

Set `SAMPLES=32` for a fast draft. The default is 96.

Units: 1 Blender unit is 1 mm. World X and Y use the PCB's own frame, with Y up, so the board sits at negative Y. Part positions are copied from `app/src/ui/boxLayout.ts`. Change both files together.

Output goes to `app/src/assets/box/` as WebP:

| Layer | Render | Ship size |
|-------|--------|-----------|
| base | 2240 x 1840 | 1680 x 1380 |
| pad | 40 px/mm | 360 x 360 |
| key | 40 px/mm | 300 x 300 |
| shoulder | 40 px/mm | 360 x 240 |
| knob | 40 px/mm | 540 x 540 |

The glass and module colours and the mic board size and position are guesses. Fix them here if the real parts differ.

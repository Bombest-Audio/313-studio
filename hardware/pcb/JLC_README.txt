JLC assembly files are a DRAFT.
- Listed: the SMD parts on the BACK (resistors, diodes, AO3401A, SS14, STEMMA QT sockets) and the 22 6x6 mm
  tactile switches on the FRONT (SW1-SW22, SHOU HAN TS665CJ, C393938, through-hole: JLC hand-solders them).
  That makes it a two-sided order (SMD back, THT front).
- Also listed for JLC: module sockets J1 J2 J4 J6, header J3, jack J5, pots RV1-RV3, LED D2, C1,
  reset SW25, power SW26.
- Pico sockets U1A/U1B (two 1x20 female rows) are absent from this BOM and CPL. Source and hand-fit them.
- Hand-fit (not stocked at JLC on 2026-10-27): SW23/SW24 right-angle PTS645VL31-2, BT1/BT2 Keystone 2460 AA holders.
- The tact switch only fits its holes one way round (6.5 x 4.5 mm legs), so its rotation can't swap the contacts.
- Positions are in mm in the Gerbers' own coordinate frame (Y up), so JLC needs no offset; rotation is KiCad's raw value.
- JLC's package rotation convention differs from KiCad's for SOD-323, SOT-23 and SMA. All of these are on the BACK.
  In JLC's 3D/placement preview check pin 1 / the cathode band of every diode (D3-D18, D1) and Q1 before paying,
  and correct the rotation in the order page where it is wrong.
- If in doubt order the bare board and hand-solder: the SMD parts are 0805 / SOD-323 / SOT-23 / SMA.

# Controller pictures

The pictures in this folder are the skins of **CryptoPad** by Crypto90,
https://github.com/Crypto90/CryptoPad, GNU AGPL 3.0 from CryptoPad 0.3.4 on (MIT up to 0.3.3): the same ones the app uses
for the display on the game picture and for the OBS overlay
(`gui/res/overlay/cryptopad`).

- **PS5** (`PS5`, `PS5 (…)`): the recoloured skins bring their own body and
  face buttons and borrow everything else from the white one (`PS5`).
- **PS4** (`PS4`, `PS4 (…)`) and **Xbox** (`Xbox`, `Xbox (…)`): the pictures
  the free colours are drawn with on those controllers (js/padshapes.js), only
  the files that drawing uses.
- **Drawn colours** (`PS4 (gold)` to `PS4 (crystal)`, `Xbox (pulse red)` to
  `Xbox (elite core blue)`): `PS4 (blue)` and `Xbox (white)` with the parts of
  their drawing coloured anew, by ControlTogether's `scripts/padcolours/make.py`.
  Each folder holds only the pictures it changes (`base.svg`, the Elite's
  `abxy.svg`); CryptoPad serves the others from the folder it is drawn from
  (`DRAWN_FROM` in `cryptopad/settings.py`).

Vectorised DualSense and DualShock 4 designs copyright (c) CrazyGrape 2021,
Creative Commons Attribution 3.0 United States,
https://creativecommons.org/licenses/by/3.0/us/

The general designs of the controllers and the logos shown on them are the
property of their respective owners (Sony Interactive Entertainment,
Microsoft).

# CryptoPad 0.3.5: any controller, your own buttons

### New

- **Map buttons.** For a controller CryptoPad doesn't know (only its triggers move in the picture, or
  its buttons come out wrong): **Setup › Your controller › Map buttons** lights up one control at a time
  on the picture. Press it once and CryptoPad goes on by itself; **Skip** any your controller doesn't
  have. Saved for that controller model and used from then on; **Standard buttons** goes back.
- **Your controller** in Setup: the controller in use, and whether CryptoPad knows its layout, reads it
  with your own buttons, or only guesses them (then the Setup tab says so too). **What CryptoPad
  hears** shows every button, axis and hat by number as you press them, with the controller's ID to
  send along when you ask for help.
- **The community's controller list** ([SDL_GameControllerDB](https://github.com/mdqinc/SDL_GameControllerDB))
  comes with CryptoPad: about a thousand controllers, each read by its real layout.

### Changed

- **The controller in use is shown.** With more than one connected, or one that shows up twice (some
  wireless receivers do), OBS shows the one you last pressed a button on, unless you choose one in Setup.
- The log names each controller as it connects, and says when CryptoPad only guesses its buttons.

### Downloads

| File | System |
| :--- | :--- |
| `CryptoPad.exe` | Windows 10 / 11 |
| `CryptoPad-macOS.zip` | macOS 11+ on Apple silicon (first start: right-click › Open) |
| `CryptoPad-Linux` | Linux x86-64 (`chmod +x`, the panel opens in the browser) |
| `SHA256SUMS.txt` | the files' checksums |

> The Console tab needs ControlTogether's `controltogether-pad`, which this build downloads from the
> ControlTogether release it was built against and verifies by checksum.

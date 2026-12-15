# CryptoPad 0.3.7: your button presses in the stream

### New

- **Button sounds.** Your viewers hear your presses: the OBS overlay plays real recordings of
  controller buttons in time with the picture, the same as ControlTogether's. PlayStation ones for the
  PS5 and PS4 controller, Xbox ones for the Xbox controller, each press a little different, a fast mash
  a soft rattle. On by default; switch them off or set their volume under **Setup › Button sounds**.
  In OBS, tick **Control audio via OBS** in the browser source: the clicks then go into your stream,
  with their own slider in the audio mixer, and not to your headset. CryptoPad's own window stays
  silent, since your controller clicks in your hands already. `?sound=0` keeps one source silent.

### Changed

- A skin made for one of ControlTogether's looks carries its look's name, and the panel now says it
  once: **Skin of the look of the same name**.
- The switches under **Setup** no longer scroll the window when you click them.

### Downloads

| File | System |
| :--- | :--- |
| `CryptoPad.exe` | Windows 10 / 11 |
| `CryptoPad-macOS.zip` | macOS 11+ on Apple silicon (first start: right-click › Open) |
| `CryptoPad-Linux` | Linux x86-64 (`chmod +x`, the panel opens in the browser) |
| `SHA256SUMS.txt` | the files' checksums |

> The Console tab needs ControlTogether's `controltogether-pad`, which this build downloads from the
> ControlTogether release it was built against and verifies by checksum.

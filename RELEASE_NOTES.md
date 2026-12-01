# CryptoPad 0.3.3: play on a console, more free colours, six places

### New

- **Play on a console or a ControlTogether game computer.** CryptoPad's Console tab now sends your
  controller to a **PS5 or PS4** over Remote Play, or to a **ControlTogether game computer** on your
  network, while it keeps drawing the controller live in OBS. It finds game computers by itself,
  pairs once with a PIN, and wakes a sleeping one. CryptoPad does not speak Remote Play itself: it
  starts **controltogether-pad**, a small program from
  [ControlTogether](https://github.com/Crypto90/ControlTogether) (AGPL-3.0), which carries the
  controller through with no picture and no sound on this computer, so it also plays with the TV off.
  Rumble and the DualSense's trigger effects come back the same way.
- **More free colours.** The free colours now cover **fifteen** PlayStation controllers and
  **seventeen** Xbox controllers, the **Elite Series 2** and the Core among them, each under its real
  name.

### Better

- **A Ko-fi code now works six times in all**, in ControlTogether and in CryptoPad: each app on each
  computer counts once. So three computers with both apps, or six with one of them.
- **All six places taken?** Move the code here with a number sent to your order's e-mail address.
- **Want to play together?** CryptoPad's Setup points to ControlTogether: friends join your game
  with a link and play on their own controllers. Free.

### Downloads

| File | System |
| :--- | :--- |
| `CryptoPad.exe` | Windows 10 / 11 |
| `CryptoPad-macOS.zip` | macOS 11+ on Apple silicon (first start: right-click › Open) |
| `CryptoPad-Linux` | Linux x86-64 (`chmod +x`, the panel opens in the browser) |
| `SHA256SUMS.txt` | the files' checksums |

> The Console tab needs ControlTogether's `controltogether-pad`, which this build downloads from the
> ControlTogether release it was built against and verifies by checksum.

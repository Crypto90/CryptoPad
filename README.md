<div align="center">

![CryptoPad](./banner.png)

# CryptoPad

**Your controller, live in OBS.** Free colours for everybody, and the controller skins of
[ControlTogether](https://controltogether.com), with a new one every Friday.

[![Release](https://img.shields.io/github/v/release/Crypto90/CryptoPad?style=for-the-badge&color=00d2ff&logo=github)](https://github.com/Crypto90/CryptoPad/releases/latest)
[![Windows · macOS · Linux](https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-a77bff?style=for-the-badge)](#download)
[![Build](https://img.shields.io/github/actions/workflow/status/Crypto90/CryptoPad/build.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white)](https://github.com/Crypto90/CryptoPad/actions)
[![AGPL 3.0](https://img.shields.io/badge/Licence-AGPL%203.0-10b981?style=for-the-badge)](./LICENSE)
[![Ko-fi](https://img.shields.io/badge/Support-Ko--fi-ff5e5b?style=for-the-badge&logo=kofi&logoColor=white)](https://ko-fi.com/crypto90)

[Download](#download) · [Skins](#controller-skins) · [OBS setup](#add-it-to-obs) · [Console](#play-on-the-console) · [Updates](#updates) · [Privacy](#what-goes-where) · [Build](#build-it-yourself)

<img src="./docs/screenshots/skins.png" alt="CryptoPad: a skin tried on, the skins from ControlTogether's looks, the next Friday's skin teased" width="860">

</div>

## What it does

CryptoPad shows the controller in your hands in an OBS browser source: every button, both triggers
as far as you pull them, the sticks where you hold them. It runs on the computer you play on; OBS can
be on the same one or on a second streaming computer.

- **Any controller.** DualSense, DualShock 4, Xbox, Switch Pro and about a thousand more, by SDL's
  controller database and the community's list that comes with CryptoPad: the buttons come out right
  on any drawing. One nobody knows you map yourself, once (**Map buttons**). **Automatic** draws the
  controller you hold (a DualSense as the PS5 controller, a DualShock 4 as the PS4 one, an Xbox
  controller as the Xbox one), or choose PS5, PS4 or Xbox for good.
- **Free colours** for everybody, each controller in its own real colours: fourteen of the PS5
  controller, fifteen of the PS4 one, seventeen of the Xbox one, the Elite Series 2 among them.
- **ControlTogether's controller skins**, our own drawings on all three controllers: one in the spirit
  of each of ControlTogether's stream looks, a new one every Friday, plus classics and our own
  materials. They arrive by themselves; no CryptoPad update needed.
- **One purchase, both apps.** A Ko-fi code or a supporter key works in CryptoPad and ControlTogether
  alike. Nobody buys twice.
- **Try a skin on** before you buy it: it shows on CryptoPad's stage, OBS keeps your own look.
- **The new skin of the week** comes with a window, once: try it on right there.
- **Play on the console.** Your controller on this computer plays on your PS5 or PS4 over Remote
  Play, or on a ControlTogether game computer (a Steam Deck, Steam Machine, PC or Mac), controller
  only, and CryptoPad keeps drawing it in OBS.
- **Button sounds.** Your stream hears your presses: real recordings of controller buttons, in time
  with the picture, as in ControlTogether. On by default, with its own volume; CryptoPad's window stays
  silent.
- **Demo mode**: the controller plays by itself while you place it in your scene.
- **One-click updates** on Windows, macOS and Linux.
- A clean, transparent overlay page: one browser source, sized as you like, a different controller
  per scene if you want.

## Download

| System | File | |
| :--- | :--- | :--- |
| **Windows 10 / 11** | [`CryptoPad.exe`](https://github.com/Crypto90/CryptoPad/releases/latest/download/CryptoPad.exe) | Start it; nothing to install. |
| **macOS 11+** (Apple silicon) | [`CryptoPad-macOS.zip`](https://github.com/Crypto90/CryptoPad/releases/latest/download/CryptoPad-macOS.zip) | Unzip, move `CryptoPad.app` to Applications. The first time, right-click it and choose **Open** (the app is not notarised by Apple). |
| **Linux** (x86-64) | [`CryptoPad-Linux`](https://github.com/Crypto90/CryptoPad/releases/latest/download/CryptoPad-Linux) | `chmod +x CryptoPad-Linux`, then start it. The panel opens in your browser. |

Every release lists its files' SHA-256 sums in `SHA256SUMS.txt`. Older versions:
[all releases](https://github.com/Crypto90/CryptoPad/releases).

**Coming from CryptoPad 0.2?** Your skin becomes its controller in the same colour (*Xbox (blue)* is
the Xbox controller in Blue), and the OBS address stays the same: your scenes keep working.
0.2 cannot update itself; download 0.3 once, and from then on CryptoPad updates with one click.

## Free colours

<img src="./docs/screenshots/colours.png" alt="The free colours of each controller" width="760">

Each controller in its own real colours, free for everybody, each under its own name:

- **PS5:** White, 30th Anniversary, Black, Chroma Indigo, Chroma Pearl, Chroma Teal, Cobalt Blue,
  Cosmic Red, Galactic Purple, Gray Camouflage, Nova Pink, Starlight Blue, Sterling Silver, Volcanic Red.
- **PS4:** Black, White, Blue, Red, Dracula, Gold, Silver, Rose Gold, Midnight Blue, Steel Black,
  Titanium Blue, Electric Purple, Sunset Orange, Green Camouflage, Crystal.
- **Xbox:** Black, White, Blue, Dracula, Pulse Red, Shock Blue, Electric Volt, Deep Pink, Velocity Green,
  Astral Purple, Stellar Shift, Mineral Camo, Arctic Camo, Elite Series 2, Elite Core White,
  Elite Core Red, Elite Core Blue.

Pick one for each controller; with **Automatic** CryptoPad draws the one of the controller you hold.
Until you pick a PS4 or Xbox colour, that controller is drawn in the one nearest to your PS5 colour
(Nova Pink: the PS4 in Rose Gold, the Xbox in Deep Pink).

## Controller skins

<img src="./docs/screenshots/skins-xbox.png" alt="A skin on the Xbox controller" width="760">

The skins are the project's own drawings, made for ControlTogether and shared with CryptoPad. Each
covers the PS5, the PS4 and the Xbox controller, so it follows whichever you hold.

- **From our looks**: one in the spirit of each of ControlTogether's stream looks, named like it and out
  on the same day. A new look, and with it a new skin, comes **every Friday**. CryptoPad shows next
  Friday's as a blurred tease, and the new one appears by itself on its day, with a window that
  shows it once: **Try it on** there, or **Not now**.
- **Earned with friends**: **Kindred**, the controller skin of ControlTogether's Kindred set. Never
  sold, not even to supporters: it is yours once three friends you invited to ControlTogether have
  played with you, and then in CryptoPad too.
- **Matching, for friends**: sets of skins that belong together, for two or for four. One item brings
  a code for each of you, and every code holds the whole set: each picks a skin of it, and you match.
- **Inspired by classics**: real controllers and colours of their time, never copied: our own names,
  no logos.
- **Our own**: materials no controller is made of.

<img src="./docs/screenshots/weekly.png" alt="The window for the new skin of the week: Lighthouse, made for the stream look of the same name" width="760">

### Getting them

| | | |
| :--- | :--- | :--- |
| **One skin** | 3 € on Ko-fi | Yours for good. Each skin card opens its Ko-fi item. |
| **A look with its skin** | 5 € on Ko-fi | ControlTogether's stream look and its skin in one code. |
| **Any 4 of your choice** | 9 € on Ko-fi | Pick them in CryptoPad or ControlTogether, one by one, whenever you like. Never a matching skin or Kindred. |
| **A matching set** | 5 € for two, 9 € for four | A code for each friend, every code the whole set. The set's card opens its Ko-fi item; its skins come only with it. |
| **Supporter** | from 4 € a month | Every skin, also each new one, while you support the project; all but Kindred, which is earned. |

Enter the code from your order's e-mail under **Supporter & purchases › Bought on Ko-fi**. A supporter
pastes the supporter key from ControlTogether (Settings › Supporter), or redeems the membership's
code: its key then comes, and renews, by itself.

- **One purchase, both apps.** The same code works in ControlTogether and in CryptoPad, six times in
  all: each app on each computer counts once. Skins picked with "any 4" are the code's for good, in
  both apps.
- **Lost your code?** CryptoPad asks for a new one, sent to the address of your order.
- **All six places taken?** Move the code here with a number sent to that address.
- **Selling or resetting a computer?** *Remove this computer from my purchases* frees its places.

<img src="./docs/screenshots/purchases.png" alt="Supporter key and Ko-fi codes" width="760">

### How it works

- CryptoPad asks ControlTogether's looks server which skins are out today and fetches their files
  once; they then work offline too. The server never lists a skin before its look's day.
- Each skin file is **signed** by the project. CryptoPad checks it with the project's **public key**
  and draws only the project's skins, and only a small, safe part of SVG (shapes, gradients,
  patterns; no text, links, images or scripts). Skin files are signed, not encrypted: nothing to
  decrypt, and CryptoPad holds no private key.
- Supporter keys are checked the same way, on your computer, without asking anybody.
- What you bought is proven by the server: with each code redeemed or skin chosen it signs a proof
  for each of your skins, bound to a key this installation made for itself, and CryptoPad checks it
  offline (the same proofs as ControlTogether's). A skin's name written into the settings file proves
  nothing. CryptoPad is open source, so a changed copy could still draw any skin: please don't. The
  skins pay for the project's work; CryptoPad itself stays free.

## Add it to OBS

<img src="./docs/screenshots/overlay.png" alt="The overlay in a scene" width="760">

1. In OBS, under **Sources**, click **+** and choose **Browser**.
2. Set the **URL** to the address CryptoPad shows at the top: `http://127.0.0.1:5001/`.
3. Give it a size, for example **800 × 650**. The controller fits any size and keeps its shape.
4. Tick **Control audio via OBS**: your button presses go into the stream, with their own slider in
   OBS's audio mixer.
5. Done. The page is transparent; the controller fades out while none is connected (you can turn
   that off under **Setup**).

**Button sounds:** the overlay plays your presses for your viewers, real controller clicks cut from
recordings (PlayStation ones for the PS5 and PS4 controller, Xbox ones for the Xbox controller), each
press a little different, a fast mash a soft rattle. They come from the OBS source only: CryptoPad's own window stays
silent, since the controller in your hands clicks already. With **Control audio via OBS** ticked
they go into the stream and not to your headset, so you don't hear your presses twice. Switch them
off or set their volume under **Setup › Button sounds** (on by default, at 50 %).

**OBS on a second computer:** use the network address under **Setup**, for example
`http://192.168.1.20:5001/`.

**A different controller per scene:** add to the address what this source should show.

| Add | Shows |
| :--- | :--- |
| `?shape=xb` | always the Xbox controller (`ds` PS5, `ds4` PS4, `auto` the one you hold) |
| `?look=colour:Xbox (blue)` | a free colour, such as `PS5 (nova pink)` or `PS4 (red)` |
| `?look=skin:night-drive` | one of your skins |
| `?hide=0` | always shown, also with no controller connected |
| `?margin=40` | room around the controller, in pixels |
| `?sound=0` | this source silent, for a second CryptoPad source in the same scene |

CryptoPad 0.2's names still work too, for example `?skin=Xbox (dracula)`.

## Play on the console

<img src="./docs/screenshots/console.png" alt="Console: playing on a Steam Machine, a ControlTogether game computer, a PS5 in rest mode beside it" width="760">

Connect your controller to your computer, by cable or Bluetooth, and play on your PS5 or PS4 with it
over Remote Play, or on a
ControlTogether game computer, while CryptoPad draws every press in OBS. Only the controller goes
there. No picture comes back, so you watch the TV or your capture card as always. Handy when the
controller has to stay on the computer, for an overlay of a console game.

1. **Your PlayStation account**, once, for PlayStations only: under **Console**, click **Sign in on
   PlayStation**, sign in on PlayStation's own page, and paste the address your browser ends on.
   CryptoPad keeps your account's number only, never your password. ControlTogether's account ID
   works too.
2. **Link it**, once: **Find on this network**, then
   - a **PlayStation**: **Link**, and enter the 8 digits the console shows under *Settings › System ›
     Remote Play › Link Device* (PS5) or *Settings › Remote Play Connection Settings › Add Device*
     (PS4);
   - a **game computer** (a Steam Deck, Steam Machine, PC or Mac running ControlTogether's game
     computer service, `controltogether-host`): **Pair**, and enter the 8-digit PIN it shows on its
     own screen (one without a screen shows it in a terminal: `controltogether-host pair`). It then
     lists this computer as "CryptoPad on …", and plugs in an Xbox 360 controller of its own for yours.
     A computer with only the ControlTogether app open is shown too, greyed: set it up as a game
     computer first.
3. **Play**: a console in rest mode is woken first; a sleeping game computer over Wake-on-LAN (Windows
   and Mac ones from ControlTogether 1.0.0 on, Linux and SteamOS before).
   If the console's user has a passcode, CryptoPad asks for it. A game computer that another app plays
   on asks whether to **Take over**; in Desktop Mode, somebody there may have to choose on its screen
   what to share. **Stop playing** gives the controller back; **Rest mode** sends a PlayStation to rest.

Any controller CryptoPad reads works, an Xbox one too: A is Cross, B Circle, X Square, Y Triangle,
View Share, Menu Options, the Xbox button PS. The console's rumble comes back to your controller, a
DualSense's haptics as rumble, and the game's light bar colour too (from a game computer: its rumble).
Adaptive triggers, the touchpad's surface and motion are not passed on yet.

- **Systems:** Windows 10 and 11, macOS 15 or newer on Apple silicon, Linux on x86-64. A PS5, or a
  PS4 with system software 8.0 or newer, on the same network (or reachable, such as through a VPN).
- **The first time**, macOS asks whether CryptoPad may find devices on your local network (allow
  it), and Windows may ask about its firewall for `controltogether-pad` (allow private networks).
  If a search on a Mac finds nothing, allow CryptoPad under *System Settings › Privacy & Security ›
  Local Network*.
- **A game computer** from before ControlTogether 1.0 needs its TV or screen on to play.
- The console's keys stay in `consoles.json` in CryptoPad's data folder, readable by you only. The
  program's own log of the last session is `controltogether-pad.log` next to it.

Remote Play itself comes from **controltogether-pad**, a separate program from
[ControlTogether](https://github.com/Crypto90/ControlTogether) (AGPL-3.0), built on chiaki-ng.
CryptoPad's builds carry it, and CryptoPad starts it and talks to it over its input and output; see
[the licence](#licence).

## Updates

CryptoPad looks for a new version on GitHub when it starts and every six hours (you can turn that off
under **Setup › Updates**). When there is one, a bar says so: **Update now** downloads it, checks it
against the release's SHA-256 sums, puts it in place of the old one and starts it again. OBS
reconnects by itself. Run from the source code, CryptoPad only tells you about it.

## What goes where

- **To ControlTogether's looks server** (`gamernova.net/api/psrpt_looks.php`, a single self-hostable
  PHP file from the ControlTogether project): the request for the list and the files of the skins that
  are out; and when you redeem or choose, your code with a random token this installation made for
  itself. No name and no e-mail address (except when you ask for a lost code or to move one); the
  server keeps no IP addresses and no log.
- **To GitHub**: the question for CryptoPad's newest release, and its download when you update.
- **To PlayStation** (`auth.api.sonyentertainmentnetwork.com`), only when you link your account: the
  code from the address you paste, to learn your account's number. Your password goes to
  PlayStation's own page in your browser, never through CryptoPad.
- **To your console or game computer**, only while you use **Console**: finding it on your network,
  linking or pairing, waking and your controller's input while you play.
- **Nowhere**: your supporter key (checked on your computer), your controller's input (only to the
  overlay on your own computer or network).

The panel (`/app`) and everything that changes a setting answer only on your own computer; the
overlay page also on your network, for a second streaming computer.

## A controller it doesn't know

<img src="./docs/screenshots/setup.png" alt="Setup: the OBS address, Your controller with Map buttons, and a different controller per scene" width="760">

**Setup › Your controller** shows the controller in use and how CryptoPad reads it: **Known layout**,
**Your own buttons**, or **Layout guessed** for one nobody has a layout for (the Setup tab says so
too). If the picture doesn't follow what you press, for example only the triggers move:

1. Click **Map buttons** and leave the controller untouched, then **Start**.
2. One control at a time lights up on the picture: press it once, and CryptoPad goes on by itself.
   **Skip** any your controller doesn't have. About a minute for all 22.
3. **Save**. CryptoPad reads every controller of that model this way from then on; **Standard buttons**
   goes back.

Many controllers also have modes (an Xbox mode, a Switch mode…): in its Xbox mode nearly every one
is known. **What CryptoPad hears** shows every button, axis and hat by number as you press them, with
the controller's ID: send it along when you ask for help with a controller.

With more than one controller connected (or one that shows up twice, as some receivers do), OBS shows
the one you last pressed a button on, unless you choose one there.

## Build it yourself

Python 3.10 or newer.

```bash
git clone https://github.com/Crypto90/CryptoPad.git
cd CryptoPad
pip install -r requirements.txt
python CryptoPad.py
```

`python CryptoPad.py --browser` opens the panel in your browser instead of a window;
`--no-window` opens nothing (the panel is then at `http://127.0.0.1:5001/app`).

**Tests:** `pip install -r requirements-dev.txt`, then `python -m pytest`. The end-to-end tests run
CryptoPad against ControlTogether's looks server with throwaway keys; they need PHP and
`CONTROLTOGETHER_LOOKS_PHP` set to that server file.

**Apps:** `build_exe.bat` on Windows, `./build.sh` on macOS and Linux (PyInstaller, `CryptoPad.spec`).
GitHub Actions builds all three on every push and publishes them on every tag.

**Remote Play:** `python scripts/fetch_helper.py` puts controltogether-pad into `cryptopad/helper/`
(the build scripts do it). To try **Console** without a console,
`CRYPTOPAD_PAD_HELPER=tests/fake_pad_helper.py python CryptoPad.py` runs it against a stand-in with
two made-up consoles that never touches the network (PIN `12345678`).

<details>
<summary>How the code is laid out</summary>

| | |
| :--- | :--- |
| `CryptoPad.py` | starts it |
| `cryptopad/app.py` | settings, skins, controller process, web server, window |
| `cryptopad/gamepad.py` | the controller, through SDL's game controller mapping or your own buttons, in a process of its own; the Map buttons' listening |
| `cryptopad/data/` | the community's controller list ([SDL_GameControllerDB](https://github.com/mdqinc/SDL_GameControllerDB), zlib licence), read by SDL |
| `cryptopad/server.py` | the overlay, the panel and their live updates (server-sent events) |
| `cryptopad/skinfile.py` | skin files: signature, allowed SVG, pictures |
| `cryptopad/skins.py`, `looksserver.py` | the skins that are out, codes, choices, supporter keys |
| `cryptopad/supporter.py`, `keys.py` | supporter keys; the project's public keys |
| `cryptopad/updater.py` | update check and one-click update |
| `cryptopad/console.py`, `psn.py` | playing on the console through controltogether-pad; the PlayStation account |
| `scripts/fetch_helper.py` | puts controltogether-pad into a build, from ControlTogether's release (`cryptopad/helper/release.json`) |
| `cryptopad/web/` | the overlay and the panel (HTML, CSS, JS) and the controller pictures |
| `tests/` | unit tests, the local server's guards, end-to-end purchases |

</details>

## Licence

CryptoPad's code is under the [GNU Affero General Public License 3.0](./LICENSE), as ControlTogether's,
from 0.3.4 on (copies of 0.3.3 and before keep the MIT licence they came with): change it and share it, and
whoever runs a changed CryptoPad for others, also as a service on the web, offers them its source. The
controller pictures keep their own notice
([`cryptopad/web/pad/NOTICE.md`](./cryptopad/web/pad/NOTICE.md): vectorised DualSense and DualShock 4
designs © CrazyGrape 2021, CC BY 3.0 US). The general designs of the controllers and their logos
belong to Sony Interactive Entertainment and Microsoft. The controller skins are the project's
artwork, downloaded at run time and licensed by the text inside each file, not by CryptoPad's licence.

The button sounds ([`cryptopad/web/sounds/presses/`](./cryptopad/web/sounds/presses/), the same
files as ControlTogether's) are cut from real recordings of controllers, each in the public domain
(Creative Commons 0 1.0) on Freesound. Thanks to their authors:

- [Freesound #235536](https://freesound.org/people/simosco/sounds/235536/) "game controller.wav" by simosco
- [Freesound #344658](https://freesound.org/people/daymonjlong/sounds/344658/) "Button Press.mp3" by daymonjlong
- [Freesound #497116](https://freesound.org/people/danlucaz/sounds/497116/) "Xbox 360 Analogue Stick Click" by danlucaz
- [Freesound #499076](https://freesound.org/people/16FPanskaVyskocil_Tom/sounds/499076/) "Touchpad, clicking.wav" by 16FPanskaVyskocil_Tom
- [Freesound #561011](https://freesound.org/people/TurboFool/sounds/561011/) "Xbox One Controller Button Mashing" by TurboFool
- [Freesound #569883](https://freesound.org/people/JM0ra/sounds/569883/) "PS dualshock controller (x, trigger, touch pad, share, analog, d pad)_mus152.wav" by JM0ra
- [Freesound #572970](https://freesound.org/people/bonesawmgraw/sounds/572970/) "Fast Xbox One Controller Click_A01.wav" by bonesawmgraw
- [Freesound #572971](https://freesound.org/people/bonesawmgraw/sounds/572971/) "Fast PS5 Controller Click_A01.wav" by bonesawmgraw
- [Freesound #611108](https://freesound.org/people/5ro4/sounds/611108/) "gamepad controller buttons triggers bumpers joysticks.wav" by 5ro4
- [Freesound #842542](https://freesound.org/people/chikunmaster/sounds/842542/) "DSi D-pad pressing" by chikunmaster
- [Freesound #871190](https://freesound.org/people/cb9382/sounds/871190/) "Controller Stick Button" by cb9382
- [Freesound #876219](https://freesound.org/people/cb9382/sounds/876219/) "PS3 Controller - Stick button" by cb9382
- [Freesound #876220](https://freesound.org/people/cb9382/sounds/876220/) "PS3 Controller - Trigger button" by cb9382
- [Freesound #876221](https://freesound.org/people/cb9382/sounds/876221/) "PS3 Controller - ✕□△◯ buttons" by cb9382

[`SOURCES.md`](./cryptopad/web/sounds/presses/SOURCES.md) there lists them with their checksums.

**controltogether-pad**, the Remote Play program CryptoPad's builds carry, is not part of CryptoPad's
code. It is a separate program from ControlTogether under the GNU AGPL 3.0 (with an OpenSSL
exception). Its source is at <https://github.com/Crypto90/ControlTogether>, the version of a build at
the tag in [`cryptopad/helper/release.json`](./cryptopad/helper/release.json). CryptoPad links none
of its code: it starts it as a program and talks to it over standard input and output
([`cryptopad/helper/NOTICE.md`](./cryptopad/helper/NOTICE.md)).

## Play together

Want more than an overlay? **[ControlTogether](https://controltogether.com)**: friends join your game
with a link and play on their own controllers. Free.

- Your console or computer games, played together over the internet, with friends in the browser or
  the app.
- The same skins for everybody in your session; CryptoPad's skins come from there.
- Your Ko-fi codes and supporter key work in both apps.
- ControlTogether also on Android phones, tablets and TVs and on iPhone and iPad:
  [controltogether.com/app](https://controltogether.com/app).

If CryptoPad is on your stream, a coffee keeps it going: [ko-fi.com/crypto90](https://ko-fi.com/crypto90) ♥

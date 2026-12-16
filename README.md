# D3V standby patch

Make ADAM Audio D3V desktop speakers wait longer before they go to standby.

The D3V switches to standby after 20 minutes without sound. Firmware 1.7 lets you turn
auto-standby off, but then the speakers stay on forever. This script picks a middle way: it
changes the 20 minutes to any time you like, from 1 minute to about 5 days (119 hours). The
speakers still turn off on their own, just later.

> **Unofficial.** Not made, checked or supported by ADAM Audio. Use at your own risk.

**Status (December 2026)**

- **macOS: works.** Tested on one pair with a 4 hour timeout. The update went through, the
  speakers stayed on well past the old 20 minutes of silence, and they went to standby on
  their own after 4 hours, as set.
- **Windows:** the script was tested against the files from ADAM's Windows installer, and
  the Windows updater finds its firmware the same way the Mac one does. Nobody has flashed
  from Windows yet. If you do, please [open an issue](../../issues) and say how it went.
- **Linux:** you can make the patched file, but ADAM has no Linux updater, so the flash
  itself needs a Mac or Windows PC for now. See [Linux](#linux).

## What you need

- D3V speakers.
- ADAM's **D3V Updater** for macOS or Windows, from
  [ADAM's D3V downloads page](https://downloads.adam-audio.com/adam-audio/desktop/d3v).
  Install it, but you do not need to run it. The script only works with the firmware file
  inside it, `D3V_MCU+DSP_V1_7_RC4.bin` (firmware 1.7).
- Python 3.8 or newer. No extra packages.
- The USB-C cable, plugged **straight into the computer** for the update. Not through a
  dock or hub.

## Know the risks

- Any firmware update can fail. This one changes one 4-byte number and nothing else.
- The bootloader that does the update is never written by updates, so ADAM's own updater
  should still be able to put stock firmware back. The bootloader code was not inspected, so
  that is very likely, not proven.
- Changing firmware may affect your warranty.
- A longer timeout means the speakers spend longer powered on with nothing playing.

## Steps on macOS

1. Install ADAM's D3V Updater in Applications.
2. Download [`d3v_standby_patch.py`](d3v_standby_patch.py) into a folder.
3. Open Terminal in that folder and run, for 4 hours:

   ```bash
   python3 d3v_standby_patch.py --hours 4 --make-updater
   ```

   This writes the patched file and builds a second app next to it,
   `D3V Updater (standby 4h).app`. ADAM's own app is not changed.
4. Quit any updater that is open. Plug the D3V straight into the Mac. Open the **new** app
   and follow its steps. Do not unplug anything until it says it is done.
5. Set your input again (see [After the update](#after-the-update)).

## Steps on Windows

1. Install ADAM's D3V Updater for Windows.
2. Install Python from [python.org](https://www.python.org/downloads/) if you do not have it.
3. Download [`d3v_standby_patch.py`](d3v_standby_patch.py) into a folder, open a terminal
   (PowerShell) in that folder and run, for 4 hours:

   ```powershell
   py d3v_standby_patch.py --hours 4 --make-updater
   ```

   (Use `python` instead of `py` if that is how Python runs on your PC.)

   This writes the patched file and makes a folder next to it, `D3V Updater (standby 4h)`,
   with a copy of ADAM's updater that uses the patched file. ADAM's installed updater is not
   changed.
4. Close any updater that is open. Plug the D3V straight into the PC. Open the new folder
   and run **`D3V Updater.exe` from there**, not from the Start menu (that one still has the
   stock firmware). Follow its steps. Do not unplug anything until it says it is done.
5. Set your input again (see [After the update](#after-the-update)).

If the script cannot find ADAM's updater, tell it where it is:

```powershell
py d3v_standby_patch.py --hours 4 --make-updater --updater "C:\path\to\D3V Updater"
```

## Linux

ADAM has no Linux updater, so for now the flash needs a Mac or Windows PC. You only do it
once, because the new timeout is stored in the speakers. The easiest way is to run the steps
above on any Mac or Windows PC.

You can still make and check the patched file on Linux. Get the stock file out of ADAM's
Windows download with `7z` (package `p7zip-full` or `7zip`):

```bash
7z x adam-audio-d3v-desktop-monitor-firmware-update-windows.zip
7z x "D3V Updater_1.0.0_x64-setup.exe" resources
python3 d3v_standby_patch.py --hours 4 --input resources/firmware/D3V_MCU+DSP_V1_7_RC4.bin
```

A Linux flasher that talks to the speaker directly is planned.

## After the update

- The update clears saved settings. The speakers start on **analog input (green LED)**,
  with no left/right swap and auto-standby on.
- **Double-press** the knob to switch to USB (cyan LED). A single press only mutes
  (steady yellow); press once more to unmute.
- **Check it:** play nothing for 25 minutes. Any sound restarts the countdown, and mute does
  not count as silence. If the speakers are still on, the patch works.

## Picking a time

| Command                                   | Standby after |
|-------------------------------------------|---------------|
| `python3 d3v_standby_patch.py --minutes 45` | 45 minutes  |
| `python3 d3v_standby_patch.py --hours 2`    | 2 hours     |
| `python3 d3v_standby_patch.py --hours 4`    | 4 hours     |
| `python3 d3v_standby_patch.py --hours 24`   | 1 day       |
| `python3 d3v_standby_patch.py --hours 119`  | the most it can do |

Add `--make-updater` on macOS or Windows to also build the updater copy. To see which
timeout a file has, run `python3 d3v_standby_patch.py --info FILE.bin`.

## Undo

- **Back to stock:** run ADAM's original D3V Updater. It writes the untouched 1.7 firmware
  and the 20 minutes come back. A future official firmware also replaces the patch.
- **Never turn off:** no patch needed. In standby, hold the knob about 8 seconds. Red
  flashing 5 times means auto-standby is off, green 5 times means it is on again. This still
  works with the patch.
- **The updater cannot find the speaker:** quit it, plug the cable straight into the
  computer, and open it again.
- **An update stops partway:** do not panic. Open the updater again and follow its steps.
  The bootloader is never touched.

## How it works

The speaker's controller runs a timer that ticks 10,000 times a second and checks the knob
and the input about every 30 ms. A signal level above 7 counts as sound and resets the clock.
While it stays at 7 or below, the firmware compares the silent time with a limit, and once it
passes the limit the speakers go to standby.

The limit is 12,000,000 ticks (1,200 seconds, 20 minutes). It is stored once, as a 4-byte
number, and read in one place:

```
4162  ldr  r0, [now]          ; tick counter, 10 kHz
4166  ldr  r1, [idle_start]   ; when silence began
416a  subs r0, r0, r1         ; ticks of silence so far
416c  ldr  r1, =12000000      ; the limit, stored at 0x41C8
416e  cmp  r0, r1
4170  bls  done               ; not long enough yet
4172  bl   enter_standby
```

The app is linked at flash address 0x2000, so the limit at 0x41C8 sits at offset **0x21C8**
in the `.bin` file. The tick counter is 32 bits, and the code subtracts in a way that
survives rollover, which is why anything up to about 119 hours works. The 8-second knob hold
only sets a flag that skips this check.

ADAM's updater sends the firmware file as it is. Neither the updater nor the firmware checks
a hash or CRC of the image, so a changed number is accepted.

More detail from the disassembly (chips, flash layout, LED colors, knob timing) is in
[docs/firmware-notes.md](docs/firmware-notes.md).

## What the script checks

- It only accepts the exact stock 1.7 RC4 file (SHA-256
  `f2486dae4ef2399db12fcb255eeab227e1533bf1eed96c9a2eaa3ef822388a38`, 22,124 bytes).
- It checks that the instruction that loads the limit is where it should be, and that the
  limit is 12,000,000.
- It changes only those 4 bytes and prints every byte it changed.
- It never edits ADAM's installed updater. It works on copies.
- On macOS the copied app has to be signed again, because swapping a file breaks ADAM's
  signature. The script does an ad-hoc signature on the copy only.

## A better fix: ask ADAM

A standby delay setting in ADAM's own updater would help everyone more than a patch. If you
want that too, ask ADAM through their
[support form](https://support.adam-audio.com/hc/en-gb/requests/new).

## No ADAM files here

This repo holds no ADAM firmware or software, and please do not add any (no `.bin` files, no
patched updaters). The script edits the copy each person already has from ADAM.

Not affiliated with or endorsed by ADAM Audio. ADAM Audio and D3V are names of ADAM Audio
GmbH. The script is shared under the [MIT License](LICENSE), as is, with no warranty.

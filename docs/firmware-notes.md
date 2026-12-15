# Notes from disassembling D3V firmware 1.7

What was learned from `D3V_MCU+DSP_V1_7_RC4.bin` (22,124 bytes) and ADAM's D3V Updater.
Chip names come from register layouts and USB IDs, not from markings on the chips, so treat
them as very likely rather than certain.

## Controller

- Nuvoton M031-family chip, ARM Cortex-M0 core, Thumb code.
- Built with Keil (ARMCC microlib) and Nuvoton's sample library.
- Registers used: SYS `0x40000000` (unlock sequence 0x59, 0x16, 0x88 at `0x40000100`),
  FMC (flash controller) `0x4000C000`, Timer0 `0x40050000`, ADC `0x40043000`, GPIO.
- Uses well under 1 KB of RAM.

## Flash layout (32 KB)

| Address           | Size        | What                                         |
|-------------------|-------------|----------------------------------------------|
| `0x0000..0x1FFF`  | 8 KB        | Bootloader. Never written by updates.        |
| `0x2000..0x766B`  | 21.6 KB     | App firmware, the `.bin` file.               |
| `0x766C..0x7DFF`  | about 1.9 KB| Unused.                                      |
| `0x7E00..0x7FFF`  | 512 bytes   | Saved settings.                              |

File offset = flash address minus `0x2000`.

## Timing

- Timer0 runs at 10 kHz (`TIMER_Open(TIMER0, ..., 10000)`). Its interrupt adds 1 to a tick
  counter at RAM `0x200000EC`.
- The main loop runs every 300 ticks (30 ms).
- SysTick is not used.

## Auto-standby

The check lives in the function at `0x40CC`:

1. Read the input level from ADC channel 15. A value above 7 counts as sound and sets
   `idle_start` (RAM `0x200000A8`) to now.
2. If the "auto-standby off" flag (RAM `0x20000027`) is set, stop here.
3. Otherwise, if `now - idle_start > LIMIT`, call the standby routine at `0x2C00`.

```
4152  ldr  r0, =0x20000027   ; auto-standby off flag
4154  ldrb r0, [r0]
4156  cmp  r0, #0
4158  bne  skip
415a  ldr  r0, =idle_start
415c  ldr  r0, [r0]
415e  cmp  r0, #0
4160  beq  start_clock        ; no silence yet: idle_start = now
4162  ldr  r0, =now
4164  ldr  r0, [r0]
4166  ldr  r1, =idle_start
4168  ldr  r1, [r1]
416a  subs r0, r0, r1         ; ticks of silence
416c  ldr  r1, [pc, #0x58]    ; LIMIT, the word at 0x41C8 (file offset 0x21C8)
416e  cmp  r0, r1
4170  bls  skip
4172  bl   0x2c00             ; enter standby
```

- Stock `LIMIT` = 12,000,000 (`00 1B B7 00` little-endian) = 20 minutes.
- The subtraction is unsigned 32-bit, so it survives counter rollover. The largest useful
  limit is `0xFFFFFFFE` ticks, about 119.3 hours.
- The limit word is used nowhere else.

## Saved settings

- One 4-byte value: byte 0 = input (0 analog, 1 USB), byte 1 = left/right swap, byte 2 =
  auto-standby off.
- Each change is written to the next blank 4-byte slot in the 512-byte settings page; the
  last written slot wins. When the page is full (128 writes) it is erased and starts again.
- A blank page means defaults: analog input, no swap, auto-standby on.
- A firmware update erases this page, which is why the speakers come back on analog input.

## Firmware integrity

- The firmware only uses flash commands read (0x00), program (0x21) and page erase (0x22).
  It does not use the flash checksum command (0x2D).
- No CRC, checksum or hash of the image was found in the firmware or in ADAM's updater.

## Knob (pin PB4, active low)

| You do                         | Speaker does                       |
|--------------------------------|------------------------------------|
| Press once                     | Mute or unmute                     |
| Press twice                    | Switch input, analog or USB        |
| Press three times              | Swap left and right                |
| Hold about 2 s                 | Standby                            |
| In standby, hold about 8 s     | Turn auto-standby off or on        |

- A press must last about 60 ms (2 loop samples) to count.
- After the first and second press the speaker waits 1 second for more presses, after the
  third half a second.
- While muted, any press just unmutes.
- The three-press swap only works when pin PA3 is high.

## LED (active low: PB14 red, PB13 green, PB12 blue)

| Color                        | Meaning                                  |
|------------------------------|------------------------------------------|
| Green                        | Analog input                             |
| Cyan                         | USB input                                |
| Red                          | Limiter working                          |
| Steady yellow                | Muted                                    |
| Yellow, 3 flashes            | Left/right swapped                       |
| Red flashes, then off        | Going to standby                         |
| Red 5 flashes / green 5      | Auto-standby turned off / on             |
| Purple pulsing               | Updating (bootloader)                    |

## Limiter

The amplifier side signals on pin PF5 (when PA3 is high) that the limiter is working, and
the LED turns red. If that lasts 3.5 seconds (35,000 ticks), the firmware appears to step
the volume down.

## USB

- USB audio is a separate chip. It reports vendor ID `0x08BB` and product ID `0x2704`,
  which belong to TI's PCM2704 USB DAC family. 48 kHz stereo plus a HID consumer-control
  interface.
- Its manufacturer string was never filled in and still reads
  "Vendor strings are placed here."

## ADAM's updater

- A Rust app built with Tauri 1 and `hidapi`, the same code for macOS and Windows.
- It speaks Nuvoton's bootloader (ISP) protocol over USB HID: `CMD_UPDATE_APROM`,
  `SYNC_PACKNO`, a checksum per packet.
- Update mode comes from the bootloader at power-on, never from the app firmware.
- It loads the firmware by its fixed name from its own resources folder:
  - macOS: `D3V Updater.app/Contents/Resources/resources/firmware/D3V_MCU+DSP_V1_7_RC4.bin`
  - Windows: `<install folder>\resources\firmware\D3V_MCU+DSP_V1_7_RC4.bin`
- The firmware file is the same in both (SHA-256
  `f2486dae4ef2399db12fcb255eeab227e1533bf1eed96c9a2eaa3ef822388a38`).

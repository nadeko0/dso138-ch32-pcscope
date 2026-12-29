# DSO138 clone as a PC oscilloscope (alpha)

I had a cheap DSO138 clone with a crushed screen. Instead of throwing it out, it
now sends samples over UART and the graph is drawn on my laptop.

**Alpha.** Tested on exactly one board.

## The story

- The board says `4A17_DSO_138_V0.1`. The chip is not an STM32 but a
  **CH32F103C8T6**, so the STM32 serial bootloader protocol gets no answer.
  The WCH one does.
- The stock firmware had no way to export data. The chip was read protected, so
  removing the protection erased it. **There is no way back to stock from here.**
- We tried the open [sickdaflip/dso0138](https://github.com/sickdaflip/dso0138)
  firmware. In our build (with our own linker script) it hung at startup waiting
  for an ADC conversion. A workaround got it booting, but we did not get usable
  captures out of it that night. That is not proof the project itself is broken
  on CH32.
- So we wrote a very small firmware that only captures and sends, plus a viewer
  in Python.

**Who did what:** the firmware and the viewer were written by Claude (an AI). I did
the hardware side: wiring, jumpers, holding tweezers for every flash, flipping
switches and checking the results.

## What works

- 1 kHz test signal reads as 1.00 kHz, 0 to 3.26 V
- Up to about 857 kS/s, 2000 samples per frame, a few frames per second
- SEN2 switch (x1 / x2 / x5) is detected
- Software trigger, pause, zero calibration, CSV export

## What does not

- The board's own screen stays blank
- SEN1 (1V / 0.1V / 10mV) cannot be read: set it in the viewer with Up/Down.
  If it does not match the board, voltages are off by 10x or 100x
- AC and GND coupling look the same
- The viewer sometimes loses the board. Cause unknown; it retries, reopens the
  port and writes `scope.log`
- Rate `9` in the firmware is broken (timer period does not fit 16 bits). The
  viewer does not use it
- The zero level (`ZERO = 2092` in `scope.py`) is from my board

## You need

- The board and its power supply
- A 3.3 V USB-UART adapter (I used an FT232RL) on J5: GND, and TX/RX crossed
- [wchisp](https://github.com/ch32-rs/wchisp) (I used 0.3.0)
- Python 3 with tkinter

## Flashing

This erases the stock firmware.

1. Close **JP2** (BOOT1 to GND) with solder.
2. Short **JP1** (BOOT0 to 3.3 V) with tweezers, press and release RESET, remove
   the tweezers.
3. If the chip is read protected, remove the protection first. In wchisp 0.3.0
   `config unprotect` sends a packet with the wrong length over serial and times
   out. What worked was sending the packet by hand at 115200 8N1: first the
   identify command, then `57 AB` + `A8 0E 00 07 00 A5 5A FF 00 FF 00 FF 00 FF
   FF FF FF` + checksum (low byte of the sum of the bytes after `57 AB`).
4. Flash, then press RESET:

```
wchisp --serial --port COM9 flash --no-reset bin/pcscope.bin
```

## Running

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
scope.bat COM9
```

Keys: Left/Right time base, Up/Down SEN1, Space pause, Z zero (with CPL on GND),
S save CSV.

## Building

`./build.sh` (needs `arm-none-eabi-gcc`). It fetches ST's CMSIS headers and
startup code and reproduces `bin/pcscope.bin`.

## Warning

This is a toy for low voltage electronics. **Never connect it to mains or
anything powered directly from mains.** The board ground is tied to your PC
through the USB adapter.

MIT license.

# Niimbot B1 — print any label roll, with or without the RFID chip

A **Python client** (USB serial + Bluetooth LE) and a reproducible
**custom-firmware patch** for the **Niimbot B1** thermal label printer. It lets
you print **third-party labels without the RFID chip** — full darkness, full
speed (~2 s per label), correct first-label alignment on any roll, and original
behaviour when you do use a tagged roll.
Reverse-engineered, built from source, and tested on real hardware.

> **At a glance**
>
> * **Printer:** Niimbot B1, hardware 6.01 / firmware 6.19
> * **Problem it solves:** stock firmware rejects cheap third-party labels with
>   an RFID chip check (`0x14`) and barely heats the head without a chip
> * **Fix:** custom firmware (RFID bypass + full heat + auto-align) + Python client
> * **Transport:** USB serial and Bluetooth LE
> * **No chip required** · **right to repair** · **MIT licensed**

* No vendor app, no cloud, no external library for the protocol itself.
* The firmware patch is **built from source** (one small build script plus a
  small C module, with its source), never distributed as a firmware image. See [`firmware/README.md`](firmware/README.md).

> **⚠️ Flashing firmware can brick your printer and voids the warranty.**
> Everything here is at your own risk. You can use the Python client with
> original (tagged) rolls without touching the firmware at all.

## Tested on real hardware

Everything in this repo was developed and tested on a **physical Niimbot B1**,
hardware **6.01**, firmware **6.19** (the only version the firmware patch
targets). The final patched firmware has been flashed onto that device and
verified in practice:

* original (tagged) rolls print **fast and full**, exactly like stock firmware;
* third-party rolls **without the chip** print at **full darkness and full
  speed** (~2 s per label, not stretched) and land on a **single label right
  away** after closing the cover — no wasted label.

During development the printer was flashed back to the **unmodified stock
firmware** many times (and again at the end), and the rollback has worked every
single time. In practice there is not much to be afraid of: keep a copy of
`B1_6.19_stock.bin` — the build requires it anyway — and you always have a
straightforward way back to the original state.

## Quick start — print from Python (no firmware change)

Requirements: Python 3.10+, and either `pyserial` (USB) or `bleak` (Bluetooth).

```sh
pip install -e .[usb]
```

Print an image (384 px wide = 48 mm; the head is 384 px @ 203 dpi):

```sh
python -m niimbot_b1                      # printer status + RFID roll info
python -m niimbot_b1 label.png -d 5       # gap labels (type 1), density 5 (darkest)
python -m niimbot_b1 receipt.png -d 5 -t 3  # continuous thermal paper (type 3)
```

Calibrate gap, black-mark, or transparent labels (the printer feeds about 15 cm):

```sh
python -m niimbot_b1 --calibrate
python -m niimbot_b1 --ble --calibrate
```

Calibration is supported for label types 1, 2, and 5. It is not available for continuous paper (type 3).

Or use it as a library:

```python
from PIL import Image
from niimbot_b1 import B1Printer

with B1Printer() as p:              # auto-detects the USB port
    print(p.heartbeat())
    print(p.rfid_info())
    p.print_image(Image.open("label.png"), density=5)
```

Bluetooth LE works the same way (`pip install -e .[ble]`, then pass `--ble`):

```sh
python -m niimbot_b1 label.png -d 5 --ble
```

See [`docs/bluetooth.md`](docs/bluetooth.md) for macOS permission notes.

## Quick start — print without the RFID chip (firmware patch)

The firmware patch removes the chip check, prints without a chip as fast and
dark as with one, seeks the label gap after the cover closes (measuring the
label pitch, so any roll works), and keeps original behaviour when a tagged
roll is present.

1. Get the two input firmware files and **build** the patched image:
   [`firmware/README.md`](firmware/README.md).
2. **Flash** it with `@mmote/niimblue-node` (or the [niim.blue](https://niim.blue)
   web flasher).
3. Print as usual — no chip required:

   ```sh
   python -m niimbot_b1 label.png -d 5       # gap labels, no chip, first label is correct
   python -m niimbot_b1 receipt.png -d 5 -t 3  # continuous paper
   ```

## What each piece does

| Piece | Purpose |
|---|---|
| `niimbot_b1/` | Python client (USB + BLE): status, RFID, printing |
| `examples/` | Small runnable examples using the API |
| `firmware/build_patched.py` | Reproducibly builds the patched firmware from two inputs |
| `firmware/module/` | C source of the gap-seek module in the firmware, and its build |
| `docs/protocol.md` | The serial/BLE protocol and command reference |
| `docs/bluetooth.md` | Bluetooth LE usage |
| `docs/third-party-labels.md` | What the RFID chip does, and your options without it |
| `docs/firmware-analysis.md` | Full reverse-engineering write-up (addresses, patches) |
| `tools/re/` | Capstone helpers used for the firmware analysis |

## Why a firmware patch?

The B1 authenticates its rolls with an RFID chip. Without a chip, stock
firmware refuses the job (`0x14`), barely heats the head (faint output), and
doesn't align the first label after the cover is closed. The patch removes
those restrictions so ordinary, cheaper label rolls work. Details and the
trade-offs (speed, darkness) are in
[`docs/third-party-labels.md`](docs/third-party-labels.md) and
[`docs/firmware-analysis.md`](docs/firmware-analysis.md).

## FAQ

**My other client prints blank labels — why?**
Some clients send an older print sequence that ends the job too early on this
firmware. This client uses the niimbluelib `B1PrintTask` sequence, which works.
See [`docs/protocol.md`](docs/protocol.md).

**The port isn't found.**
List devices with `npx @mmote/niimblue-node scan`, or pass the port explicitly
with `-p /dev/cu.usbmodemB1_<serial>` (macOS) / `/dev/ttyACM0` (Linux).

**Bluetooth aborts with exit code 134 on macOS.**
Grant the terminal Bluetooth permission: *System Settings → Privacy & Security
→ Bluetooth*.

**Will I lose the original firmware?**
No — the build requires the unmodified firmware as an input, so you always have
a copy to flash back. Rollback instructions are in
[`firmware/README.md`](firmware/README.md).

## Attribution

* Print sequence: [MultiMote/niimbluelib](https://github.com/MultiMote/niimbluelib) (MIT).
* "Variant B" community patch (used as the firmware build base):
  [lotabout/niimbot](https://github.com/lotabout/niimbot).
* Reference client for the (non-working-on-B1) old sequence:
  [AndBondStyle/niimprint](https://github.com/AndBondStyle/niimprint).
* Official, unmodified firmware images: [fw.niim.blue](https://fw.niim.blue).

## License

[MIT](LICENSE) for the code and documentation in this repository. The firmware
input files are obtained separately and are not distributed here.

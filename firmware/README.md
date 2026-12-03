# Firmware patch — build & flash

This directory lets you reproduce the patched **Niimbot B1** firmware
(`B1_6.19_hybrid1_fastnochip_k.bin`) that:

1. **Prints without an RFID chip** on third-party labels, at full darkness and
   full speed (~2 s per label). The stock firmware refuses the job with error
   `0x14` and otherwise prints faint and slow when no chip is present.
2. **Seeks the label gap after the cover is closed even without a chip** and
   measures the label pitch, so the first print lands on a single label on any
   roll (no wasted label, no manual alignment).
3. **Keeps original behaviour when a tagged (original) roll is used**, and
   never refuses a used-up, cloned or unwritable chip with `0x14`.

Only firmware **6.19 / hardware 6.01** is supported. This is the same version
family used by the community patch it builds on.

> **⚠️ Flashing firmware can brick your printer, voids the warranty, and is
> entirely at your own risk.** Read this page fully before flashing. Keep a
> copy of the unmodified firmware (`B1_6.19_stock.bin`) so you can roll back.

## What this repo does (and does not) ship

The patched firmware is **built, not distributed**. This directory contains a
small build script and the two upstream firmware files are *not* included:

| File | Where you get it |
|---|---|
| `B1_6.19_stock.bin` (input) | Niimbot's public firmware server: [fw.niim.blue/stable/B1/B1_6.19.bin](https://fw.niim.blue/stable/B1/B1_6.19.bin) |
| `B1_6.19_density_coeff.bin` (input) | Community patch "[variant B](https://github.com/lotabout/niimbot)" (branch `niimbot-hw6.01`) |
| `B1_6.19_hybrid1_fastnochip_k.bin` (output, **recommended**) | Produced by `python firmware/build_patched.py` |
| `B1_6.19_density_align7.bin`, `B1_6.19_density_align7_nolock.bin` (outputs, older) | Produced by the same command |

The build script applies four patches on top of `density_coeff`, each on top
of the previous one (see
[`../docs/firmware-analysis.md`](../docs/firmware-analysis.md) for the full
reverse-engineering write-up):

* **align3** — no-chip gap seeking after cover close.
* **align7** — heating-time multipliers conditional on the tag.
* **nolock** — never refuse a tagged roll with error `0x14` (used-up, cloned
  or unwritable tag).
* **fast** — full-speed, full-darkness printing without a chip and gap
  seeking by the measured label pitch. Adds a small module compiled from C
  after the end of the stock image (484 bytes, embedded in the build script
  and checked by MD5). Its source is in [`module/`](module/), and
  `python firmware/module/build_module.py` rebuilds it with
  `arm-none-eabi-gcc` and checks it matches the embedded bytes.

The older align7 images are still written for comparison: they print without
a chip at full darkness, but slowly (~5 s per label).

## Prerequisites

* **Python 3.10+** — to run the build script (standard library only).
* **Node.js** — to flash via [`@mmote/niimblue-node`](https://www.npmjs.com/package/@mmote/niimblue-node),
  *or* the [niim.blue](https://niim.blue) web flasher.
* The printer connected over USB (or Bluetooth).

## Step 1 — get the input firmware

Download the unmodified firmware and verify its MD5:

```sh
curl -L -o firmware/B1_6.19_stock.bin https://fw.niim.blue/stable/B1/B1_6.19.bin
md5sum firmware/B1_6.19_stock.bin        # macOS: md5 firmware/B1_6.19_stock.bin
# expect: fd9efd1441b5f05ca46c310b8d162dc1
```

Download the "variant B" community patch from
[`lotabout/niimbot`](https://github.com/lotabout/niimbot) (branch
`niimbot-hw6.01`) and place it as `firmware/B1_6.19_density_coeff.bin`. Verify:

```sh
md5sum firmware/B1_6.19_density_coeff.bin
# expect: 1553badbc6b1b53cb36919786149e2de
```

> All expected checksums are listed in [`MD5SUMS`](MD5SUMS).

## Step 2 — build the patched firmware

```sh
python firmware/build_patched.py            # writes fast (+ the older align7, align7_nolock)
python firmware/build_patched.py --keep-align3 --verbose   # also write the intermediate + disassembly
```

The script verifies the output MD5 for you:

```
align3  md5 78dcde4bd7a4a21dfb965b40d7607cc0  OK
align7  md5 540ef521d7416cfe1eb561b6effcb0b4  OK
nolock  md5 6fd1612be6fb0cfb0ffb27808df3c44c  OK
fast    md5 1ef71a305f4e2ef42a7e48ec911bbdfb  OK
wrote B1_6.19_density_align7.bin
wrote B1_6.19_density_align7_nolock.bin
wrote B1_6.19_hybrid1_fastnochip_k.bin
```

If it reports `MISMATCH`, your input files are not the expected firmware — do
**not** flash anything until it says `OK`.

## Step 3 — flash

Flash over USB serial (the printer powers off afterwards; turn it back on with
the button):

```sh
npx @mmote/niimblue-node flash -t serial \
  -a /dev/cu.usbmodemB1_<serial> -n 6.19 -f firmware/B1_6.19_hybrid1_fastnochip_k.bin
```

Replace `/dev/cu.usbmodemB1_<serial>` with your printer's port (on macOS it
looks like `/dev/cu.usbmodemB1_XXXX`; on Linux `/dev/ttyACM0`). List devices
with:

```sh
npx @mmote/niimblue-node scan
```

Bluetooth flashing is also possible (`-t ble -a "B1-<serial>"`).

### Alternative: flash from the browser (niim.blue)

No Node.js needed — [niim.blue](https://niim.blue) uses the same
`niimbluelib` firmware upload as the CLI. Use a Chromium-based browser
(Chrome, Edge); Web Serial / Web Bluetooth are not available in Firefox or
Safari.

1. Open [niim.blue](https://niim.blue), pick **Serial** (USB) or
   **Bluetooth** and connect to the printer.
2. Open the printer info dropdown → **Firmware update**.
3. **Browse...** → select `B1_6.19_hybrid1_fastnochip_k.bin`. The version field is
   filled from the file name; make sure it reads `6.19`.
4. Click **Burn** and confirm. Wait until the upload counter finishes; the
   printer then shuts down. Turn it back on with the button.

Rollback works the same way with `B1_6.19_stock.bin`.

> **macOS note:** `npx` can fail with an npm-cache permission error
> (`EPERM`, root-owned files in `~/.npm`). If so, run the CLI directly from the
> cache:
> ```sh
> node ~/.npm/_npx/*/node_modules/@mmote/niimblue-node/cli.mjs flash \
>   -t serial -a /dev/cu.usbmodemB1_<serial> -n 6.19 -f firmware/B1_6.19_hybrid1_fastnochip_k.bin
> ```

## Step 4 — verify

After turning the printer back on, print a test label and check the status:

```sh
pip install -e .[usb]                     # install the client (or: uv add --optional usb)
python -m niimbot_b1                      # heartbeat + RFID info
python -m niimbot_b1 label.png -d 5       # gap labels (type 1)
python -m niimbot_b1 receipt.png -d 5 -t 3  # continuous thermal paper (type 3)
```

What you should see:

* **No chip** (`rfid_ok: False`): the print is dark, ~2 s per label, not
  stretched (a 10 mm feature prints as 10 mm), and lands on a single label
  immediately after closing the cover — no blank "alignment" print needed.
* **With a chip** (`rfid_ok: True`): fast printing (~2 s per label), full
  darkness, original behavior.

## Rolling back to stock

```sh
npx @mmote/niimblue-node flash -t serial \
  -a /dev/cu.usbmodemB1_<serial> -n 6.19 -f firmware/B1_6.19_stock.bin
```

## Troubleshooting

* **Printer not found** — confirm the port with `npx @mmote/niimblue-node scan`
  and that no other app (phone app, another terminal) is connected.
* **Bluetooth requires macOS permission** — grant the terminal *System
  Settings → Privacy & Security → Bluetooth*, otherwise the process aborts
  (exit code 134).
* **`0x14` / WriteRfidFail on stock firmware** — expected; the stock firmware
  refuses to print without a chip. Flash the patched firmware to remove this.
* **Flashing stops with a timeout on Node.js 26** — `@mmote/niimblue-node`
  times out during the upload on Node 26; Node 22 works.
* **A timeout right after closing the cover** — for a second or two after the
  cover is closed the printer is busy aligning and reading the chip, and a
  status request can go unanswered. Wait for the feed to stop before printing;
  if the client reports a timeout, the label usually prints anyway.

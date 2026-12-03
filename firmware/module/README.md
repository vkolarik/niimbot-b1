# Gap-seek module (C)

Source of the small module that the recommended firmware
(`B1_6.19_hybrid1_fastnochip_k.bin`) appends after the end of the stock image
at `0x0102e614`. It makes the printer measure the label pitch after the cover
is closed, so the first label lands right on any roll without a chip. The
reasoning and the hardware results are in
[`../../docs/firmware-analysis.md`](../../docs/firmware-analysis.md).

| File | Purpose |
|---|---|
| `mod_align_measure.c` | the policy: measure `g + L`, back up by `g + 2L − B0` |
| `hooks_measure.c` | the two entry points stock firmware branches to |
| `hal_stock.c`, `hal_stock_measure.c` | the only code that touches stock firmware symbols |
| `fw_hal.h`, `fw_align_measure.h`, `fw.h` | interfaces and stock declarations |
| `build_module.py` | compile, link at `0x0102e614`, compare with the embedded bytes |

You do **not** need this to build the firmware: `build_patched.py` contains
the compiled module (484 bytes) and checks it by MD5. Use it to verify those
bytes or to change the module:

```sh
python firmware/module/build_module.py          # needs arm-none-eabi-gcc
python firmware/module/build_module.py --disasm
```

The embedded bytes were produced by Arm GNU Toolchain 15.2.Rel1; another
compiler version may generate different (but equivalent) code, in which case
the script reports `DIFFERS`.

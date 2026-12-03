"""Build the C module that the ``fast`` firmware appends after the stock image.

``build_patched.py`` embeds the compiled module as bytes, so building the
firmware needs no ARM toolchain. This script rebuilds those bytes from the C
sources in this directory and checks they are identical to the embedded ones,
so you can verify (or change) what goes into the printer.

Requires ``arm-none-eabi-gcc`` (the embedded bytes were produced by Arm GNU
Toolchain 15.2.Rel1; other versions may generate different code).

Usage::

    python firmware/module/build_module.py [--out module.bin] [--disasm]
"""

import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from build_patched import FAST_MODULE, FAST_MODULE_ADDR, FAST_MODULE_MD5  # noqa: E402

# Order of compilation = order in the image.
SOURCES = ["hal_stock.c", "hal_stock_measure.c", "mod_align_measure.c", "hooks_measure.c"]

# Stock firmware 6.19 symbols the module uses (functions with the Thumb bit).
SYMBOLS = {
    "tag_data": 0x0002E458,
    "tag_geometry": 0x0002E4B8,
    "feed_request_gap_seek": 0x01017C2F,
    "feed_request_align": 0x01017C49,
    "motor_step": 0x01017167,
    "feed_state": 0x000200C8,
    "heap_alloc": 0x010280B9,
    "hybrid_state_anchor": 0x0002E5CC,
}

# Free space after the stock image, up to the end of the flash window.
AREA_END = 0x01038000

CFLAGS = [
    "-mthumb", "-mcpu=cortex-m0", "-mfloat-abi=soft", "-Os", "-ffreestanding",
    "-nostdlib", "-fno-common", "-fno-builtin", "-fomit-frame-pointer",
    "-std=c11", "-Wall", "-Wextra", "-Werror",
]
LDFLAGS = ["-mthumb", "-mcpu=cortex-m0", "-nostdlib", "-Wl,--build-id=none"]

# Entry points the firmware hooks call; build_patched.py branches to these.
ENTRIES = {"fw_hook_mode3_label_len": 0x0102E7B4, "fw_hook_mode3_step": 0x0102E7C4}


def run(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{' '.join(cmd)}\n{r.stdout}{r.stderr}")
    return r.stdout


def linker_script() -> str:
    lines = [f"PROVIDE({name} = {addr:#010x});" for name, addr in SYMBOLS.items()]
    lines += [
        "SECTIONS {",
        f"  .module {FAST_MODULE_ADDR:#010x} : {{ *(.text*) *(.rodata*) }}",
        "  /DISCARD/ : { *(.ARM.attributes) *(.comment) *(.note*) }",
        "}",
        f'ASSERT(SIZEOF(.module) <= {AREA_END - FAST_MODULE_ADDR}, "module too large")',
    ]
    return "\n".join(lines) + "\n"


def check_sections(elf: Path) -> None:
    # A writable section would need startup code to initialise it; the module
    # has none (state lives in stock RAM).
    for line in run(["arm-none-eabi-readelf", "-S", "-W", str(elf)]).splitlines():
        if "]" not in line:
            continue
        cols = line.split("]", 1)[1].split()
        if len(cols) >= 7 and cols[0].startswith(".") and "W" in cols[6] and int(cols[4], 16):
            sys.exit(f"writable section {cols[0]} in the module")


def entries(elf: Path) -> dict[str, int]:
    out = {}
    for line in run(["arm-none-eabi-nm", str(elf)]).splitlines():
        addr, _, name = line.split()
        if name in ENTRIES:
            out[name] = int(addr, 16) & ~1
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, help="also write the module bytes here")
    ap.add_argument("--disasm", action="store_true", help="print the module disassembly")
    args = ap.parse_args(argv)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "module.ld").write_text(linker_script())
        objs = []
        for src in SOURCES:
            obj = tmp / (Path(src).stem + ".o")
            run(["arm-none-eabi-gcc", *CFLAGS, f"-I{HERE}", "-c", str(HERE / src), "-o", str(obj)])
            objs.append(str(obj))
        elf = tmp / "module.elf"
        run(["arm-none-eabi-gcc", *LDFLAGS, "-T", str(tmp / "module.ld"), *objs, "-o", str(elf)])
        check_sections(elf)
        raw = tmp / "module.bin"
        run(["arm-none-eabi-objcopy", "-O", "binary", "--only-section=.module", str(elf), str(raw)])
        data = raw.read_bytes()
        found = entries(elf)
        if args.disasm:
            print(run(["arm-none-eabi-objdump", "-d", str(elf)]))

    if args.out:
        args.out.write_bytes(data)
        print(f"wrote {args.out}")
    md5 = hashlib.md5(data).hexdigest()
    print(f"module  {len(data)} B  md5 {md5}")
    for name, addr in ENTRIES.items():
        ok = found.get(name) == addr
        print(f"  {name:26s} {found.get(name, 0):#010x}  {'OK' if ok else f'MISMATCH (expected {addr:#010x})'}")
    if data == FAST_MODULE:
        print("identical to the module embedded in build_patched.py")
        return 0
    print(f"DIFFERS from the embedded module (md5 {FAST_MODULE_MD5}) - different compiler version, or changed sources")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

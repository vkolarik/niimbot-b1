"""Build the patched Niimbot B1 firmware (``B1_6.19_hybrid1_fastnochip_k.bin``).

This is the reproducible build for the firmware described in
``docs/firmware-analysis.md``. It starts from two inputs you must obtain
yourself (see ``firmware/README.md``):

* ``B1_6.19_stock.bin``         — the unmodified 6.19 firmware from
  https://fw.niim.blue/stable/B1/B1_6.19.bin
* ``B1_6.19_density_coeff.bin`` — the "variant B" community patch from
  https://github.com/lotabout/niimbot (branch ``niimbot-hw6.01``)

It applies two patches on top of ``density_coeff``:

1. **align3** — make the printer seek the label gap after the cover is closed
   *without* an RFID tag, so the first print lands on a single label.
2. **align7** — make heating-time multipliers conditional on the RFID tag, so
   printing is fast with a tagged (original) roll and full/dark without one.

A third, optional image is written next to it:

3. **nolock** — align7 that never refuses a tagged roll with error ``0x14``
   (used-up, cloned or unwritable tag) and keeps full heat on an over-used roll.

The recommended image is built on top of nolock:

4. **fast** — fast, full-darkness printing without a chip (~2 s per label, same
   as a tagged roll) and gap seeking by the measured label pitch, so the first
   label lands right on any roll. Written as ``B1_6.19_hybrid1_fastnochip_k.bin``.

The only dependency is the Python standard library (``capstone`` is optional and
only used for a pretty disassembly of the helpers when ``--verbose`` is passed).

Usage::

    python firmware/build_patched.py [--keep-align3] [--verbose]
"""

import argparse
import hashlib
import struct
import sys
from pathlib import Path

BASE = 0x01010000  # image base address (Cortex-M0, Thumb)

FIRMWARE_DIR = Path(__file__).resolve().parent
SRC_COEFF = FIRMWARE_DIR / "B1_6.19_density_coeff.bin"
SRC_STOCK = FIRMWARE_DIR / "B1_6.19_stock.bin"
OUT_ALIGN3 = FIRMWARE_DIR / "B1_6.19_density_align3.bin"
OUT_ALIGN7 = FIRMWARE_DIR / "B1_6.19_density_align7.bin"
OUT_NOLOCK = FIRMWARE_DIR / "B1_6.19_density_align7_nolock.bin"
OUT_FAST = FIRMWARE_DIR / "B1_6.19_hybrid1_fastnochip_k.bin"

EXPECTED_LEN = 124436
MD5_ALIGN3 = "78dcde4bd7a4a21dfb965b40d7607cc0"
MD5_ALIGN7 = "540ef521d7416cfe1eb561b6effcb0b4"
MD5_NOLOCK = "6fd1612be6fb0cfb0ffb27808df3c44c"
MD5_FAST = "1ef71a305f4e2ef42a7e48ec911bbdfb"


def enc_bl(addr: int, target: int) -> bytes:
    """Return 4 little-endian bytes of a Thumb ``BL`` (T4) encoding."""
    imm32 = target - (addr + 4)
    assert imm32 % 2 == 0 and -(1 << 24) <= imm32 < (1 << 24), f"bl out of range {addr:#x}->{target:#x}"
    imm25 = imm32 & 0x1FFFFFF
    S = (imm25 >> 24) & 1
    I1 = (imm25 >> 23) & 1
    I2 = (imm25 >> 22) & 1
    imm10 = (imm25 >> 12) & 0x3FF
    imm11 = (imm25 >> 1) & 0x7FF
    J1 = I1 ^ S ^ 1
    J2 = I2 ^ S ^ 1
    hw1 = 0xF000 | (S << 10) | imm10
    hw2 = 0xD000 | (J1 << 13) | (J2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def off(addr: int) -> int:
    return addr - BASE


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


# --- Patch 1: align3 ---------------------------------------------------------
# After three failed RFID reads (no tag present) the dispatch function normally
# branches to the no-chip fallback (0x102543E), which *clears* the "align" flag
# [0x20637]. We redirect it to a helper that calls the fallback first and then
# sets the flag, mirroring the success path. We also NOP the tag-present check
# in the align block so the gap seek runs without a tag.

ALIGN3_HELPER = 0x1010140
ALIGN3_FALLBACK = 0x102543E
ALIGN3_DISPATCH_BL = 0x1025512
ALIGN3_TAG_CHECK = 0x1025832


def apply_align3(fw: bytearray) -> None:
    # 1. NOP the tag-present check in the align block (bne -> nop;nop).
    at = off(ALIGN3_TAG_CHECK)
    assert fw[at : at + 2] == b"\x1c\xd1", fw[at : at + 2].hex()
    fw[at : at + 2] = b"\x00\xbf"

    # 2. Helper in the empty space after the vector table:
    #      push {lr}         ; bl 0x102543E (fallback)
    #      movs r0, #1       ; ldr r1, [pc, #4]   ; strb r0, [r1]  (set [0x20637])
    #      pop {pc}          ; .word 0x00020637
    helper = b""
    helper += b"\x00\xb5"                                  # push {lr}
    helper += enc_bl(ALIGN3_HELPER + 2, ALIGN3_FALLBACK)   # bl 0x102543E
    helper += b"\x01\x20"                                  # movs r0, #1
    helper += b"\x01\x49"                                  # ldr r1, [pc, #4]
    helper += b"\x08\x70"                                  # strb r0, [r1]
    helper += b"\x00\xbd"                                  # pop {pc}
    helper += b"\x00\x00"                                  # pad
    helper += struct.pack("<I", 0x00020637)                # literal

    assert len(helper) == 20, len(helper)
    at = off(ALIGN3_HELPER)
    assert fw[at : at + len(helper)] == b"\x00" * len(helper), "helper space not zero"
    fw[at : at + len(helper)] = helper

    # 3. Redirect the dispatcher's no-chip branch to the helper.
    at = off(ALIGN3_DISPATCH_BL)
    old_bl = fw[at : at + 4]
    assert old_bl == enc_bl(ALIGN3_DISPATCH_BL, ALIGN3_FALLBACK), old_bl.hex()
    fw[at : at + 4] = enc_bl(ALIGN3_DISPATCH_BL, ALIGN3_HELPER)


# --- Patch 2: align7 ---------------------------------------------------------
# "Variant B" raised the heating-time *multipliers* to 400.0f (needed to print
# dark without a tag), but with a tag the firmware takes a fast motor path, so a
# line takes longer to print than the motor takes to advance -> the print is
# stretched ~2x. align7 restores the original multipliers and ramp, then routes
# every ``bl fmul`` through a helper that only substitutes 400.0f when no tag is
# present. Result: fast with a tag, full/dark without one.

ALIGN7_HELPER = 0x1010160
FMUL = 0x1026156
# (address, length) of literal pools that variant B changed to 400.0f.
ALIGN7_POOLS = [(0x1011E60, 16), (0x1016600, 4), (0x1016614, 20), (0x1016D4C, 20)]
ALIGN7_RAMP = (0x102D21C, 200)  # motor ramp table that variant B replaced
ALIGN7_BL_SITES = [
    0x1011D26, 0x1011D10, 0x1011DDC, 0x1011DF2, 0x1016208, 0x101622C,
    0x101623A, 0x1016248, 0x1016276, 0x1016284, 0x1016296, 0x1016954,
    0x1016A32, 0x1016990, 0x10169D6, 0x10169E4, 0x10169F6, 0x1016A20,
]


def apply_align7(fw: bytearray, stock: bytes) -> None:
    # 1. Restore the original literal pools and motor ramp from stock.
    for addr, n in ALIGN7_POOLS + [ALIGN7_RAMP]:
        fw[off(addr) : off(addr) + n] = stock[off(addr) : off(addr) + n]
    # A non-multiplier literal inside one of those pools must stay untouched.
    assert fw[off(0x1016610) : off(0x1016614)] == struct.pack("<I", 0x2E48C)

    # 2. Helper in the empty space after the vector table:
    #      push {r2, lr}              ; ldr r2, [pc, #16]   ; =0x0002e458
    #      ldrb r2, [r2, #8]          ; tag-present
    #      cmp r2, #1                 ; beq +0 (skip next if tagged)
    #      ldr r1, [pc, #12]          ; =400.0f
    #      bl fmul                    ; pop {r2, pc}
    #      .word 0x0002e458, 0x43c80000
    h = b""
    h += b"\x04\xb5"                              # push {r2, lr}
    h += b"\x04\x4a"                              # ldr r2, [pc, #16]
    h += b"\x12\x7a"                              # ldrb r2, [r2, #8]
    h += b"\x01\x2a"                              # cmp r2, #1
    h += b"\x00\xd0"                              # beq +0
    h += b"\x03\x49"                              # ldr r1, [pc, #12]
    h += enc_bl(ALIGN7_HELPER + 0xC, FMUL)        # bl fmul
    h += b"\x04\xbd"                              # pop {r2, pc}
    h += b"\x00\x00"                              # pad
    h += struct.pack("<II", 0x0002E458, 0x43C80000)  # literals

    assert len(h) == 28
    at = off(ALIGN7_HELPER)
    assert fw[at : at + len(h)] == b"\x00" * len(h), "helper space not zero"
    fw[at : at + len(h)] = h

    # 3. Redirect every heating multiplier ``bl fmul`` to the helper.
    for addr in ALIGN7_BL_SITES:
        at = off(addr)
        assert fw[at : at + 4] == enc_bl(addr, FMUL), hex(addr)
        fw[at : at + 4] = enc_bl(addr, ALIGN7_HELPER)


# --- Patch 3: nolock (optional) ----------------------------------------------
# Error 0x14 is bit 19 of the status word [0x20614 + 0x14]. variant B already
# skips the no-tag path that sets it (0x10254C2), but four more paths still set
# it with a tag present: used > total (0x1024E8A), 5 failed tag writes
# (0x1024EC8), tag UUID mismatch (0x1025012) and 15 tag I/O failures
# (0x10259BA). Each does ``movs rX, #1; lsls rX, #19; orrs`` — make it OR in 0.
# Two more spots drop an over-used roll (used > total) to the no-tag heat mode;
# NOP their ``bhi``. Ported from i-am-fatik/niimbot-b1-rs.

NOLOCK_LOCKS = [
    (0x1024E8A, b"\x01\x23", b"\x00\x23"),  # movs r3, #1 -> #0
    (0x1024EC8, b"\x01\x22", b"\x00\x22"),  # movs r2, #1 -> #0
    (0x1025012, b"\x01\x22", b"\x00\x22"),
    (0x10259BA, b"\x01\x22", b"\x00\x22"),
]
NOLOCK_OVERUSE = [(0x1016126, b"\x01\xd8"), (0x101DB42, b"\x0c\xd8")]  # bhi -> nop


def apply_nolock(fw: bytearray) -> None:
    for addr, old, new in NOLOCK_LOCKS:
        at = off(addr)
        assert fw[at : at + 2] == old, (hex(addr), fw[at : at + 2].hex())
        fw[at : at + 2] = new
    for addr, old in NOLOCK_OVERUSE:
        at = off(addr)
        assert fw[at : at + 2] == old, (hex(addr), fw[at : at + 2].hex())
        fw[at : at + 2] = b"\x00\xbf"


# --- Patch 4: fast (recommended) ---------------------------------------------
# Built on top of nolock. Three changes:
#
# a) Gap seek by *measured* label pitch. Without a chip the firmware backs up by
#    the label length of the last tagged roll, which is wrong for any other
#    roll. A small module compiled from C (appended after the stock image) hooks
#    two points of the gap-seek routine (feed mode 3): it measures the pitch
#    ``g + L`` (gap + label) while feeding forward and then backs up by
#    ``g + 2L - B0``, which leaves the head exactly where stock firmware puts it
#    with a chip. With a chip the routine behaves exactly like stock. The align3
#    and align7 helpers are re-encoded to use only caller-saved registers.
# b) Full heat without a chip. ``set density`` (command 0x21) forces the
#    attenuated heating mode ``[0x204ca] = 3`` when no tag is present, which is
#    why no-chip printing was faint and slow (~5 s/label). Retarget its branch
#    past that store: no-chip rolls now print like tagged ones (~2 s/label).
# c) Original multipliers everywhere. With full heat the align7 substitution of
#    400.0f would stretch no-chip prints ~1.8x (same mechanism as variant B with
#    a chip), so the helper's ``beq`` becomes an unconditional ``b``.

FAST_MODULE_ADDR = 0x102E614  # first byte after the stock image
FAST_MODULE_MD5 = "8356b43e9f0cd6b6777a7b000b500e8b"
FAST_MODULE = bytes.fromhex(
    "10b5f9f74ffd10bd70b50a4d04002e68002e01d0286870bdf9f744fdb042fad0"
    "03000419a34201d12860f4e71e700133f8e7c046cce50200024b187a01384342"
    "5841704758e4020010b5e9f7e6fa10bd10b5e9f7effa10bd10b5e8f77afd10bd"
    "014bd879c0b27047b8e40200014b987bc0b27047b8e40200014bd878c0b27047"
    "c8000200014bd8707047c046c8000200014b9878c0b27047c8000200014b9869"
    "7047c046c8000200014b98617047c046c8000200014bd8697047c046c8000200"
    "014bd8617047c046c8000200014b186a7047c046c8000200014b18627047c046"
    "c8000200014bd8807047c046c800020070b5fff7c1ff012304000020a3424041"
    "fff7aaff012c14d9fff7e0ff06008020c0053043fff7e0fffff7baff0500022c"
    "08d1002805d10320fff7acff2800fff7c7ff70bd0128fcd1fff7bcff0d4c0500"
    "3440a3088342f4d8fff7a8ff45190020ac4200d2281bfff7bfff0020fff7a4ff"
    "0020fff7adff0020fff78cff0248fff7b9ffdee7ffffffbfffff000010b5fff7"
    "5bff041e07d0fff76bff0400fff76eff0100200010bd0220fff774ff0121f8e7"
    "10b5024b5b68984710bdc046ece7020110b5024b9b68984710bdc046ece70201"
    "6d6561737572652d70697463682028616c69676e31352900d4e7020191e70201"
    "05e70201"
)
# (address, old, new) byte edits on top of nolock.
FAST_EDITS = [
    # align3 helper: push {r4,lr}; movs r2,#1; ldr r3,=flag; strb r2,[r3]; pop {r4,pc}; nop
    (0x1010140, b"\x00\xb5", b"\x10\xb5"),
    (0x1010146, b"\x01\x20\x01\x49\x08\x70\x00\xbd\x00\x00", b"\x01\x22\x01\x4b\x1a\x70\x10\xbd\xc0\x46"),
    # align7 helper: push {r4,lr}; ldr r3,=tag; ldrb r3,[r3,#8]; cmp r3,#1; b (c); ...; pop {r4,pc}; nop
    (0x1010160, b"\x04\xb5\x04\x4a\x12\x7a\x01\x2a\x00\xd0", b"\x10\xb5\x04\x4b\x1b\x7a\x01\x2b\x00\xe0"),
    (0x1010170, b"\x04\xbd\x00\x00", b"\x10\xbd\xc0\x46"),
    # feed mode 3: label length for the back-up -> module (a)
    (0x1017A1A, b"\xe8\x79\xa9\x7b", enc_bl(0x1017A1A, 0x102E7B4)),
    # feed mode 3, state 8: step backwards -> module (a)
    (0x1017B0A, enc_bl(0x1017B0A, 0x1017166), enc_bl(0x1017B0A, 0x102E7C4)),
    # set density: no tag -> skip ``[0x204ca] = 3`` (b)
    (0x101DB38, b"\x11\xd0", b"\x15\xd0"),
]


def apply_fast(fw: bytearray) -> None:
    for addr, old, new in FAST_EDITS:
        at = off(addr)
        assert fw[at : at + len(old)] == old, (hex(addr), fw[at : at + len(old)].hex())
        fw[at : at + len(new)] = new
    assert len(fw) == off(FAST_MODULE_ADDR) and md5(FAST_MODULE) == FAST_MODULE_MD5
    fw += FAST_MODULE


def disasm_helpers(fw: bytes) -> None:
    try:
        from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
    except ImportError:
        print("(install 'capstone' for a pretty disassembly of the helpers)")
        return
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    for label, addr, n in (("align3", ALIGN3_HELPER, 20), ("align7", ALIGN7_HELPER, 28)):
        print(f"\n--- {label} helper @ {addr:#010x} ---")
        for ins in md.disasm(bytes(fw[off(addr) : off(addr) + n]), addr):
            print(f"{ins.address:#010x}  {ins.bytes.hex():10s} {ins.mnemonic:8s} {ins.op_str}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep-align3", action="store_true", help="also write the intermediate align3 image")
    ap.add_argument("--verbose", action="store_true", help="print helper disassembly")
    args = ap.parse_args(argv)

    if not SRC_COEFF.exists():
        sys.exit(f"missing input {SRC_COEFF.name} (see firmware/README.md)")
    if not SRC_STOCK.exists():
        sys.exit(f"missing input {SRC_STOCK.name} (see firmware/README.md)")

    coeff = SRC_COEFF.read_bytes()
    stock = SRC_STOCK.read_bytes()
    assert len(coeff) == EXPECTED_LEN, len(coeff)
    assert len(stock) == EXPECTED_LEN, len(stock)

    fw = bytearray(coeff)
    apply_align3(fw)
    align3 = bytes(fw)
    print(f"align3  md5 {md5(align3)}  {'OK' if md5(align3) == MD5_ALIGN3 else 'MISMATCH (expected ' + MD5_ALIGN3 + ')'}")
    if md5(align3) != MD5_ALIGN3:
        sys.exit("align3 did not build as expected — input files may be wrong")

    apply_align7(fw, stock)
    align7 = bytes(fw)
    print(f"align7  md5 {md5(align7)}  {'OK' if md5(align7) == MD5_ALIGN7 else 'MISMATCH (expected ' + MD5_ALIGN7 + ')'}")
    if md5(align7) != MD5_ALIGN7:
        sys.exit("align7 did not build as expected — input files may be wrong")

    nolock = bytearray(align7)
    apply_nolock(nolock)
    nolock = bytes(nolock)
    print(f"nolock  md5 {md5(nolock)}  {'OK' if md5(nolock) == MD5_NOLOCK else 'MISMATCH (expected ' + MD5_NOLOCK + ')'}")
    if md5(nolock) != MD5_NOLOCK:
        sys.exit("nolock did not build as expected — input files may be wrong")

    fast = bytearray(nolock)
    apply_fast(fast)
    fast = bytes(fast)
    print(f"fast    md5 {md5(fast)}  {'OK' if md5(fast) == MD5_FAST else 'MISMATCH (expected ' + MD5_FAST + ')'}")
    if md5(fast) != MD5_FAST:
        sys.exit("fast did not build as expected — input files may be wrong")

    if args.keep_align3:
        OUT_ALIGN3.write_bytes(align3)
        print(f"wrote {OUT_ALIGN3.name}")
    OUT_ALIGN7.write_bytes(align7)
    print(f"wrote {OUT_ALIGN7.name}")
    OUT_NOLOCK.write_bytes(nolock)
    print(f"wrote {OUT_NOLOCK.name}")
    OUT_FAST.write_bytes(fast)
    print(f"wrote {OUT_FAST.name}")

    if args.verbose:
        disasm_helpers(align7)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

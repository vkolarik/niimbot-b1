/* Declarations of stock firmware 6.19 symbols used by the module.
 *
 * Addresses are not written here: build_module.py generates a linker script
 * that PROVIDEs each name at its address in the stock image.
 */
#ifndef FW_H
#define FW_H

#include <stdint.h>

/* RFID tag data (0x0002e458): +0x08 tag present, +0x0e used, +0x4e total,
 * +0x60 label geometry. */
extern volatile uint8_t tag_data[];

/** Is a tag loaded? The same test the firmware does at 0x0102582e. */
static inline int tag_present(void)
{
    return tag_data[8] == 1;
}

/** 0x0002e4b8 – `tag_data+0x60`; +7 and +0xe label length, +0xa gap. */
extern volatile uint8_t tag_geometry[];

/** 0x01017c2e – feed mode 2 (gap seek), argument = step period. */
extern void feed_request_gap_seek(uint32_t period);

/** 0x01017c48 – feed mode 3 (align after cover close), argument = step period. */
extern void feed_request_align(uint32_t period);

/** 0x01017166 – `motor_step(dir)`: one motor step, dir != 0 is backwards. */
extern void motor_step(uint32_t dir);

/** `feed_state` (0x000200c8) – paper feed state of modes 1–3.
 *
 * Only the fields the module needs; the rest is padding to keep the offsets.
 */
struct feed_state {
    uint8_t state_pad0;   /* +0x00 */
    uint8_t delay;        /* +0x01 */
    /** +0x02 gap sensor sample from the last tick (1 = gap). Mode 3
     * overwrites it with a live reading on every tick (0x01017b68). */
    uint8_t gap_prev;
    /** +0x03 phase: 0 back up, 1 settle; the module adds 2 and 3. */
    uint8_t phase;
    uint8_t delay7;       /* +0x04 */
    uint8_t backlash;     /* +0x05 */
    uint16_t limit;       /* +0x06 step limit; exceeding it = error bit 7 */
    uint8_t pad8[0x10];   /* +0x08 … +0x17 (modes 1 and 2) */
    uint32_t pitch;       /* +0x18 steps since the start of state 8 */
    uint32_t label;       /* +0x1c steps, zeroed at the start of phase 3 */
    uint32_t section;     /* +0x20 length of the current section in steps */
};

extern volatile struct feed_state feed_state;

/** 0x010280b8 – the stock firmware's malloc. Returns `block + 4`, takes
 * `(size + 11) & ~7` bytes, never returns NULL in practice (the heap has no
 * upper bound and grows towards the stack) and is not reentrant. */
extern void *heap_alloc(uint32_t size);

#endif /* FW_H */

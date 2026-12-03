/* The module's interface to the hardware – the only place that knows stock.
 *
 * Modules (`mod_*.c`) call only this. Firmware declarations (`fw.h`) and
 * addresses are known only to the HAL implementation (`hal_stock*.c`), so a
 * module could be moved to another firmware version or tested on a host.
 *
 * Units are firmware units: the motor makes 32 steps per millimetre
 * (203 dpi = 8 dots/mm, 4 steps per dot); a step period is in microseconds
 * per step (valid range 1…30000).
 *
 * Rules for module code, all following from where the hooks run:
 *
 * 1. No waiting loops. The watchdog (~5.6 s) is fed by the main loop, a hung
 *    module resets the printer into the same image again. HardFault is a
 *    single `bx lr`, so a fault also ends in a watchdog reset.
 * 2. The module never feeds the watchdog itself.
 * 3. No `wfi`/`wfe`, `cpsid`/`cpsie`, `msr`, `svc` or `bkpt`.
 * 4. No static variables: the module lives in flash and there is no startup
 *    code to initialise `.data`/`.bss`. State lives in stock RAM.
 * 5. Never call the stock `uart_printf`: it busy-waits on the UART and needs
 *    368 B of stack.
 * 6. The mode 3 hooks run in the TIM1 interrupt (IRQ 14, priority 2). Time
 *    spent there delays the motor step and the millisecond tick, so the
 *    budget is microseconds, and `fw_alloc`/`fw_state` must not be called
 *    from there (`heap_alloc` has no critical section). Measurement state
 *    therefore lives in the stock `feed_state`, like the stock state does.
 */
#ifndef FW_HAL_H
#define FW_HAL_H

#include <stdint.h>

/** Valid step period range (`motor_set_period`). */
#define FW_PERIOD_MIN 1u
#define FW_PERIOD_MAX 30000u

/* --- module state --------------------------------------------------------- */

/**
 * One allocation from the stock heap (`heap_alloc`). Allocate once at init,
 * never free, at most 256 B, never from an interrupt.
 */
void *fw_alloc(uint32_t size);

/**
 * Module state: one zeroed allocation per boot, anchored in an unused last
 * word of the stock `.bss` (`hybrid_state_anchor`, 0x0002e5cc), which the
 * startup code zeroes on every boot. `size` must be the same on every call.
 */
void *fw_state(uint32_t size);

/* --- label and tag -------------------------------------------------------- */

/** Is an RFID tag loaded? (`tag_data+8 == 1`, the stock test at 0x0102582e) */
int fw_tag_present(void);

/* --- paper feed ----------------------------------------------------------- */

/** Mode 2 – seek the gap edge (`feed_request_gap_seek`, 0x01017c2e). */
void fw_feed_gap_seek(uint32_t period);

/**
 * Mode 3 – align after the cover is closed (`feed_request_align`,
 * 0x01017c48). Backs up by `L − 12.7 mm`, where `L` is the label length from
 * the tag; without a tag `L` is left over from the last tagged roll.
 */
void fw_feed_align(uint32_t period);

/* --- pitch measurement inside mode 3 -------------------------------------- */

/** One motor step; `back != 0` is backwards (what stock does in state 8). */
void fw_motor_step(uint32_t back);

/**
 * Label length from the tag, low and high factor (`tag_geometry+7` and
 * `+0xe`). Stock multiplies them right after the hooked reads at 0x01017a1e.
 */
uint32_t fw_tag_label_len(void);
uint32_t fw_tag_label_mul(void);

/** Feed state machine phase – `feed_state.phase` (+0x03). */
uint32_t fw_feed_phase(void);
void fw_feed_set_phase(uint32_t phase);

/** Live gap sensor sample – `feed_state.gap_prev` (+0x02), 1 = gap. */
uint32_t fw_feed_gap(void);

/** Steps since the start of state 8 – `feed_state.pitch` (+0x18). */
uint32_t fw_feed_pitch(void);
void fw_feed_set_pitch(uint32_t steps);

/** Steps since the start of the label phase – `feed_state.label` (+0x1c). */
uint32_t fw_feed_label(void);
void fw_feed_set_label(uint32_t steps);

/**
 * Length of the current section in steps – `feed_state.section` (+0x20).
 * State 8 runs until `pitch` reaches `section`, so setting `section` tells
 * the state machine how far to back up.
 */
uint32_t fw_feed_section(void);
void fw_feed_set_section(uint32_t steps);

/** Step limit – `feed_state.limit` (+0x06), 16 bit; exceeding it is error bit 7. */
void fw_feed_set_limit(uint32_t steps);

#endif /* FW_HAL_H */

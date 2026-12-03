/* Interface of the "measure the pitch inside mode 3 and back up by it" policy.
 *
 * The decision is made on every feed tick inside the mode 3 state machine,
 * so the policy has one operation per hook (`hooks_measure.c`):
 *
 * | Stock site | Stock code | Operation |
 * |---|---|---|
 * | 0x01017a1a (state 7) | `ldrb r0,[r5,#7]; ldrb r1,[r5,#0xe]` | `label_len` |
 * | 0x01017b0a (state 8) | `movs r0,#1; bl motor_step` | `step` |
 *
 * Both run in the TIM1 interrupt (IRQ 14, priority 2), see `fw_hal.h`.
 */
#ifndef FW_ALIGN_MEASURE_H
#define FW_ALIGN_MEASURE_H

#include <stdint.h>

typedef struct {
    /** Short name, kept in the image for identification. */
    const char *name;
    /**
     * Label length for the back-up – hook in state 7.
     *
     * Returns **both** bytes stock multiplies right after the hook
     * (`muls r0, r1, r0`): the low 32 bits are `r0`, the high ones `r1`.
     * That is why the return type must stay `uint64_t`.
     */
    uint64_t (*label_len)(void);
    /**
     * One tick of state 8 – hook instead of `bl motor_step(1)`.
     *
     * Responsible for exactly one motor step: stock continues with the rest
     * of state 8 (the `pitch`/`label` counters, the `section` test).
     */
    void (*step)(void);
} fw_align_measure_policy;

/** The policy the hooks use. Defined exactly once, in `mod_align_*.c`. */
extern const fw_align_measure_policy fw_align_measure_active;

#endif /* FW_ALIGN_MEASURE_H */

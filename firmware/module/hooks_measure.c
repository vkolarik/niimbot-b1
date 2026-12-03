/* Entry points from stock into the measuring policy: two hooks inside mode 3.
 *
 * The signatures are those of the code they replace (`fw_align_measure.h`),
 * so `label_len` returns `uint64_t` and `step` nothing. The hooks decide
 * nothing themselves; they hand control to the policy.
 */
#include "fw_align_measure.h"
#include "fw_hal.h"

/**
 * Replaces `ldrb r0,[r5,#7]; ldrb r1,[r5,#0xe]` at 0x01017a1a – the label
 * length state 7 uses for the back-up.
 */
uint64_t fw_hook_mode3_label_len(void)
{
    return fw_align_measure_active.label_len();
}

/**
 * Replaces `bl motor_step` at 0x01017b0a – the backwards step in state 8.
 */
void fw_hook_mode3_step(void)
{
    fw_align_measure_active.step();
}

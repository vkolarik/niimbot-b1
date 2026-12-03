/* The measuring part of `fw_hal.h`: `feed_state`, `motor_step`, tag geometry.
 *
 * `feed_state` is `volatile`, so every access below is a real read or write
 * of stock RAM that the compiler may not reorder or drop. Field offsets are
 * in `struct feed_state` in `fw.h`.
 */
#include "fw.h"
#include "fw_hal.h"

void fw_motor_step(uint32_t back)
{
    motor_step(back);
}

uint32_t fw_tag_label_len(void)
{
    return tag_geometry[7];
}

uint32_t fw_tag_label_mul(void)
{
    return tag_geometry[0xE];
}

uint32_t fw_feed_phase(void)
{
    return feed_state.phase;
}

void fw_feed_set_phase(uint32_t phase)
{
    feed_state.phase = (uint8_t)phase;
}

uint32_t fw_feed_gap(void)
{
    return feed_state.gap_prev;
}

uint32_t fw_feed_pitch(void)
{
    return feed_state.pitch;
}

void fw_feed_set_pitch(uint32_t steps)
{
    feed_state.pitch = steps;
}

uint32_t fw_feed_label(void)
{
    return feed_state.label;
}

void fw_feed_set_label(uint32_t steps)
{
    feed_state.label = steps;
}

uint32_t fw_feed_section(void)
{
    return feed_state.section;
}

void fw_feed_set_section(uint32_t steps)
{
    feed_state.section = steps;
}

void fw_feed_set_limit(uint32_t steps)
{
    feed_state.limit = (uint16_t)steps;
}

/* Gap seek without a chip by the *measured* label pitch.
 *
 * Without a chip stock firmware runs feed mode 3 with the label length `L`
 * of the last tagged roll, so it backs up by `L − B0` with a foreign `L` and
 * leaves the head up to ~22 mm off. This module measures the pitch `g + L`
 * (gap + label) while feeding forward and then backs up by `g + 2L − B0`:
 *
 *     stock with a tag backs up by (L − B0) from the gap edge;
 *     the measurement travels one pitch (g + L) further forward;
 *     back-up = (L − B0) + (g + L) = g + 2L − B0
 *
 * `B0` is the sensor-to-head distance (12.7 mm + calibration). The resulting
 * head position depends on neither `L` nor `g` and matches stock firmware
 * with a tag.
 *
 * What the module deliberately does not do:
 *
 * * pick a different feed mode by the sensor (mode 2 always wastes a label);
 * * keep state of its own – the hooks run in the TIM1 interrupt, so the
 *   measurement lives in the stock `feed_state`;
 * * change anything with a tag: `label_len` returns the stock bytes and the
 *   measuring phases never start, so tagged rolls behave exactly like stock.
 */
#include "fw_align_measure.h"
#include "fw_hal.h"

/** Phases in `feed_state.phase` (0 and 1 are stock: back up and settle). */
#define PHASE_REVERSE 0u  /* stock: back up by `section` */
#define PHASE_IN_GAP 2u   /* forward, still in the gap where state 6 ended */
#define PHASE_ON_LABEL 3u /* forward across a label, `label` counts its length */

/** Bit that keeps the section target out of reach while measuring. */
#define OUT_OF_REACH (1u << 30)

/** No step limit; the measurement runs forward past the limit from state 1. */
#define NO_STEP_LIMIT 0xFFFFu

/* --- 1. label length for the back-up: hook in state 7 --------------------- */

static uint64_t measure_label_len(void)
{
    if (fw_tag_present()) {
        return (uint64_t)fw_tag_label_len() | ((uint64_t)fw_tag_label_mul() << 32);
    }
    /* Without a tag the length is from the last roll, so it is not used: the
     * back-up comes out as `B0` and the measurement takes care of the rest. */
    fw_feed_set_phase(PHASE_IN_GAP);
    return 0u | (1ull << 32);
}

/* --- 2. measurement and back-up: hook in state 8 -------------------------- */

static void measure_step(void)
{
    uint32_t phase = fw_feed_phase();
    uint32_t section;
    uint32_t gap;
    uint32_t b0;
    uint32_t label;
    uint32_t pitch2;

    fw_motor_step(phase >= PHASE_IN_GAP ? 0u : 1u);
    if (phase < PHASE_IN_GAP) {
        return; /* phases 0/1: stock back-up and settle */
    }

    /* While measuring, state 8 must not reach the section target. */
    section = fw_feed_section() | OUT_OF_REACH;
    fw_feed_set_section(section);

    gap = fw_feed_gap();

    if (phase == PHASE_IN_GAP) {
        if (gap != 0u) {
            return; /* still in the gap */
        }
        fw_feed_set_phase(PHASE_ON_LABEL);
        fw_feed_set_label(0u); /* from now on the label length is counted */
        return;
    }

    /* Phase 3: wait for the next gap. */
    if (gap != 1u) {
        return;
    }

    b0 = section & ~OUT_OF_REACH;
    label = fw_feed_label();
    if (label < b0 / 4u) {
        return; /* under ~3 mm: sensor bounce at the gap edge, not a label */
    }

    /* `g + 2L - B0`. The back-up never goes below zero: for `g + 2L <= B0`
     * (a label under ~6 mm, which does not exist) it does not move at all,
     * so `section` cannot wrap around to 4 billion steps. */
    pitch2 = fw_feed_pitch() + label; /* = g + 2L */
    fw_feed_set_section(pitch2 > b0 ? pitch2 - b0 : 0u);
    fw_feed_set_pitch(0u);
    fw_feed_set_label(0u);
    fw_feed_set_phase(PHASE_REVERSE);
    fw_feed_set_limit(NO_STEP_LIMIT);
}

const fw_align_measure_policy fw_align_measure_active = {
    .name = "measure-pitch (align15)",
    .label_len = measure_label_len,
    .step = measure_step,
};

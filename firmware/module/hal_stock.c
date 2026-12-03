/* `fw_hal.h` implemented on top of the stock firmware functions.
 *
 * Together with `hal_stock_measure.c` this is the only part of the module
 * that includes `fw.h` and is therefore tied to firmware 6.19.
 *
 * `fw_alloc`, `fw_state` and the two `fw_feed_*` requests are not called by
 * the pitch-measuring policy; they are kept so that the built module matches
 * the one flashed and tested on hardware byte for byte.
 */
#include "fw.h"
#include "fw_hal.h"

void *fw_alloc(uint32_t size)
{
    return heap_alloc(size);
}

/* State anchor: the last word of the stock `.bss` (0x0002e5cc), unused by the
 * stock firmware. `volatile`, because it is foreign RAM: the compiler must not
 * drop a read just because nothing in the module writes it. */
extern volatile uint32_t hybrid_state_anchor;

void *fw_state(uint32_t size)
{
    volatile unsigned char *p;
    uint32_t i;

    if (hybrid_state_anchor != 0u) {
        return (void *)(uintptr_t)hybrid_state_anchor;
    }

    p = heap_alloc(size);
    if (p == 0) {
        /* The anchor stays zero, so the next call tries again. */
        return 0;
    }
    /* `heap_alloc` does not zero the block. */
    for (i = 0; i < size; i++) {
        p[i] = 0;
    }
    hybrid_state_anchor = (uint32_t)(uintptr_t)p;
    return (void *)(uintptr_t)p;
}

int fw_tag_present(void)
{
    return tag_present();
}

void fw_feed_gap_seek(uint32_t period)
{
    feed_request_gap_seek(period);
}

void fw_feed_align(uint32_t period)
{
    feed_request_align(period);
}

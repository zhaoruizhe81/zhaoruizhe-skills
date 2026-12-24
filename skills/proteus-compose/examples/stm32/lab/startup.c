#include "lab.h"

static void tick(void) { REG(0xe000e010u) = 0; }

/* HSI 8 MHz. Short slots use DWT, long waits sleep until a SysTick interrupt. */
void delay_us(unsigned us) {
    if (us < 100u) {
        unsigned start = REG(0xe0001004u);
        while (REG(0xe0001004u) - start < 8u*us) {}
    } else {
        REG(0xe000e014u) = us*8u - 1u;
        REG(0xe000e018u) = 0;
        REG(0xe000e010u) = 7;
        __wfi();
    }
}

void Reset_Handler(void) {
    REG(0x40021018u) = 0x1du;
    REG(0xe000edfc) |= 1u << 24;
    REG(0xe0001004) = 0;
    REG(0xe0001000) |= 1u;
    run();
    for (;;) { __wfi(); }
}

typedef void (*Handler)(void);
__attribute__((section("RESET"), used))
const struct { unsigned sp; Handler entries[15]; } vectors = {
    0x20005000u, {Reset_Handler, 0,0,0,0,0,0,0,0,0,0,0,0,0, tick}
};

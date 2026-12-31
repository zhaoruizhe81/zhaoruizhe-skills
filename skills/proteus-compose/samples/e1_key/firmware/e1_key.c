/* AT89C51, 12 MHz. One startup sweep, then wait for an active-low key. */
#include <REG51.H>

static void tick_10ms(void) {
    TH0 = 0xD8;
    TL0 = 0xF0;
    TF0 = 0;
    TR0 = 1;
    while (!TF0) {}
    TR0 = 0;
}

void main(void) {
    unsigned char mode = 0, step = 0, ticks = 0;
    unsigned char key, last = 0, stable = 0;
    TMOD = 0x01;
    P1 = 0xFF;
    for (;;) {
        key = (~P1) & 0x0F;
        if (key == last && key != stable) {
            stable = key;
            if (key == 1 || key == 2 || key == 4 || key == 8) {
                mode = key;
                step = ticks = 0;
            }
        }
        last = key;
        if (ticks == 0) {
            switch (mode) {
                case 0: /* Power-on self-test, no automatic mode changes. */
                    if (step == 8) { P3 = 0xFF; mode = 0xFF; break; }
                    P3 = ~(1u << step);
                    ++step;
                    break;
                case 1: P3 = ~(1u << (step++ & 7)); break;
                case 2: P3 = ~(0x80u >> (step++ & 7)); break;
                case 4: P3 = (step++ & 1) ? 0x55 : 0xAA; break;
                case 8: P3 = (step++ & 1) ? 0xFF : 0x00; break;
            }
        }
        tick_10ms();
        if (++ticks == 25) ticks = 0;
    }
}

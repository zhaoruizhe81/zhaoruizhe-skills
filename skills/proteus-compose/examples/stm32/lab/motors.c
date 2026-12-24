#include "lab.h"

static void servo_pulse(void)
{
    out('A', 1, 1);
    delay_us(1500);
    out('A', 1, 0);
}

void run(void)
{
    unsigned i, frame;
    for (i = 1; i <= 5; ++i)
        mode('A', i, 2);
    delay_us(2000);

    /* Use the low part of each 20 ms frame for an eight-step burst.
       Change both DIR lines only while STEP and PWM are idle. */
    for (frame = 0; frame < 2; ++frame) {
        servo_pulse();
        out('A', 3, 1 - frame);
        out('A', 5, frame);
        delay_us(1500);
        for (i = 0; i < 8; ++i) {
            out('A', 2, 1);
            out('A', 4, 1);
            delay_us(250);
            out('A', 2, 0);
            out('A', 4, 0);
            delay_us(750);
        }
        delay_us(9000);
    }
    servo_pulse();
    for (;;)
        delay_us(1000);
}

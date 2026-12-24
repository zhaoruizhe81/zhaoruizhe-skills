#include "lab.h"

void run(void)
{
    unsigned i, row = 0;
    RESULT(0) = 0;
    out('A', 0, 1);
    mode('A', 0, 8);
    out('C', 13, 1);
    mode('C', 13, 2);
    for (i = 6; i <= 9; ++i) {
        out('B', i, 1);
        mode('B', i, i < 8 ? 2 : 8);
    }
    for (i = 1; i <= 11; ++i) {
        out('A', i, i == 8 || i == 9);
        mode('A', i, 2);
    }

    for (;;) {
        unsigned pressed = !in('A', 0);
        unsigned segments = row ? 0x5B : 0x06;
        out('C', 13, !pressed);
        out('A', 11, pressed);

        /* Read both pulled-up columns and latch the last key, numbered 1..4. */
        out('B', 6 + row, 0);
        delay_us(10);
        for (i = 0; i < 2; ++i)
            if (!in('B', 8 + i))
                RESULT(0) = 1 + 2 * row + i;

        /* Both common cathodes stay off while abcdefg changes. */
        for (i = 0; i < 7; ++i)
            out('A', 1 + i, (segments >> i) & 1);
        out('A', 8 + row, 0);
        out('A', 10, pressed);
        delay_us(250);
        out('A', 10, 0);
        delay_us(690);
        out('A', 8 + row, 1);
        out('B', 6 + row, 1);
        row ^= 1;
    }
}

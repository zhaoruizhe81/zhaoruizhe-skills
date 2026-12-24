/* Negative control for sampling. No sweep, P3.0 stays low. */
#include <REG51.H>

void main(void) {
    P3 = 0xFE;
    for (;;) {}
}

/* AT89C51, 12 MHz. Drive an LED, an enable line and a digital pulse train. */
#include <REG51.H>
sbit KEY_IN = P2^3;
sbit STATUS_LED = P1^5;
sbit DRIVE = P3^0;
sbit ENABLE_N = P3^1;

static void wait_ticks(unsigned char h, unsigned char l) {
    TH0 = h;
    TL0 = l;
    TF0 = 0;
    TR0 = 1;
    while (!TF0) {}
    TR0 = 0;
}

void main(void) {
    TMOD = 0x01;
    KEY_IN = 1;
    DRIVE = 0;
    for (;;) {
        if (!KEY_IN) {
            STATUS_LED = ENABLE_N = 0;
            DRIVE = 1;
            wait_ticks(0xff, 0x16); /* 234 ticks plus instructions */
            DRIVE = 0;
            wait_ticks(0xfd, 0x26); /* 730 ticks plus instructions */
        } else {
            STATUS_LED = ENABLE_N = 1;
            DRIVE = 0;
        }
    }
}

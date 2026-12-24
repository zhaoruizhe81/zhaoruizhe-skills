/* AT89C51. Common cathode, two digits. Blank both before switching segments. */
#include <REG51.H>

static void dwell(void) {
    TH0 = 0xfc;
    TL0 = 0x18;
    TF0 = 0;
    TR0 = 1;
    while (!TF0) {}
    TR0 = 0;
}

void main(void) {
    TMOD = 0x01;
    for (;;) {
        P2 = 0xff;
        P1 = 0x86;
        P2 = 0xfe;
        dwell();
        P2 = 0xff;
        P1 = 0x5b;
        P2 = 0xfd;
        dwell();
    }
}

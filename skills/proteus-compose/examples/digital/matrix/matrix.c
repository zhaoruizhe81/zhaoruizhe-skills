/* AT89C51. Select one row at a time, columns pulled up by P1. */
#include <REG51.H>

static unsigned char scan(unsigned char row, unsigned char a, unsigned char b,
                          unsigned char c, unsigned char d) {
    unsigned char columns;
    P1 = row;
    TH0 = 0xff;
    TL0 = 0x38;
    TF0 = 0;
    TR0 = 1;
    while (!TF0) {}
    TR0 = 0;
    columns = P1 & 0x0f;
    if (columns == 0x0e) return a;
    if (columns == 0x0d) return b;
    if (columns == 0x0b) return c;
    if (columns == 0x07) return d;
    return 0xff;
}

void main(void) {
    unsigned char codeword;
    TMOD = 0x01;
    for (;;) {
        codeword = scan(0xef, 0xc0, 0xf9, 0xa4, 0xb0);
        codeword &= scan(0xdf, 0x99, 0x92, 0x82, 0xf8);
        codeword &= scan(0xbf, 0x80, 0x90, 0x88, 0x83);
        codeword &= scan(0x7f, 0xc6, 0xa1, 0x86, 0x8e);
        P2 = codeword;
    }
}

#include <stdint.h>
#include "node.h"

#if NODE == 1
#define GPIOB_IDR (*(volatile uint32_t *)0x40020410u)
#define GPIOB_BSRR (*(volatile uint32_t *)0x40020418u)
#define SCL (1u<<13)
#define SDA (1u<<14)

#define NOP8() do { \
    __nop(); __nop(); __nop(); __nop(); __nop(); __nop(); __nop(); __nop(); \
} while (0)

static void bus_delay(void) {
    NOP8(); NOP8(); NOP8(); NOP8(); NOP8(); NOP8();
}

static int write_byte(unsigned byte) {
    unsigned bit;
    int ack;
    for (bit=0x80;bit;bit>>=1) {
        GPIOB_BSRR=(byte&bit) ? SDA : SDA<<16;
        bus_delay();
        GPIOB_BSRR=SCL;
        bus_delay();
        GPIOB_BSRR=SCL<<16;
    }
    GPIOB_BSRR=SDA;
    bus_delay();
    GPIOB_BSRR=SCL;
    bus_delay();
    ack=(GPIOB_IDR&(SCL|SDA))==SCL;
    GPIOB_BSRR=SCL<<16;
    return ack;
}

static int transfer(unsigned type,const uint8_t *data,unsigned length) {
    int ok;
    GPIOB_BSRR=SCL|SDA;
    bus_delay();
    if ((GPIOB_IDR&(SCL|SDA))!=(SCL|SDA)) return 0;
    GPIOB_BSRR=SDA<<16;
    bus_delay();
    GPIOB_BSRR=SCL<<16;
    ok=write_byte(0x3c<<1) && write_byte(type);
    while (ok && length--) ok=write_byte(*data++);
    GPIOB_BSRR=(SCL|SDA)<<16;
    bus_delay();
    GPIOB_BSRR=SCL;
    bus_delay();
    GPIOB_BSRR=SDA;
    bus_delay();
    return ok;
}

/* 5x7 columns ordered 0-9, A-Z, plus, minus. */
static const uint8_t font[][5]={
    {0x3e,0x51,0x49,0x45,0x3e},{0x00,0x42,0x7f,0x40,0x00},
    {0x42,0x61,0x51,0x49,0x46},{0x21,0x41,0x45,0x4b,0x31},
    {0x18,0x14,0x12,0x7f,0x10},{0x27,0x45,0x45,0x45,0x39},
    {0x3c,0x4a,0x49,0x49,0x30},{0x01,0x71,0x09,0x05,0x03},
    {0x36,0x49,0x49,0x49,0x36},{0x06,0x49,0x49,0x29,0x1e},
    {0x7e,0x11,0x11,0x11,0x7e},{0x7f,0x49,0x49,0x49,0x36},
    {0x3e,0x41,0x41,0x41,0x22},{0x7f,0x41,0x41,0x22,0x1c},
    {0x7f,0x49,0x49,0x49,0x41},{0x7f,0x09,0x09,0x09,0x01},
    {0x3e,0x41,0x49,0x49,0x7a},{0x7f,0x08,0x08,0x08,0x7f},
    {0x00,0x41,0x7f,0x41,0x00},{0x20,0x40,0x41,0x3f,0x01},
    {0x7f,0x08,0x14,0x22,0x41},{0x7f,0x40,0x40,0x40,0x40},
    {0x7f,0x02,0x0c,0x02,0x7f},{0x7f,0x04,0x08,0x10,0x7f},
    {0x3e,0x41,0x41,0x41,0x3e},{0x7f,0x09,0x09,0x09,0x06},
    {0x3e,0x41,0x51,0x21,0x5e},{0x7f,0x09,0x19,0x29,0x46},
    {0x46,0x49,0x49,0x49,0x31},{0x01,0x01,0x7f,0x01,0x01},
    {0x3f,0x40,0x40,0x40,0x3f},{0x1f,0x20,0x40,0x20,0x1f},
    {0x3f,0x40,0x38,0x40,0x3f},{0x63,0x14,0x08,0x14,0x63},
    {0x07,0x08,0x70,0x08,0x07},{0x61,0x51,0x49,0x45,0x43},
    {0x08,0x08,0x3e,0x08,0x08},{0x08,0x08,0x08,0x08,0x08}
};

static void glyph(char c,uint8_t *pixels) {
    const uint8_t *columns=0;
    unsigned j;
    if (c>='0' && c<='9') columns=font[(unsigned)(c-'0')];
    else if (c>='A' && c<='Z') columns=font[(unsigned)(c-'A'+10)];
    else if (c=='+') columns=font[36];
    else if (c=='-') columns=font[37];
    for (j=0;j<5;++j) pixels[j]=columns ? columns[j] : 0;
    pixels[5]=0;
}

static int draw_run(unsigned row,unsigned first,unsigned count,const char *text) {
    uint8_t pixels[DISPLAY_COLS*6];
    unsigned col=first*6, i;
    uint8_t commands[3]={(uint8_t)(0xb0+2*row),(uint8_t)(col&15),(uint8_t)(0x10+(col>>4))};
    for (i=0;i<count;++i) glyph(text[i],pixels+i*6);
    return transfer(0,commands,sizeof commands) && transfer(0x40,pixels,count*6);
}

void oled_service(unsigned ms,char lines[DISPLAY_ROWS][DISPLAY_COLS+1]) {
    static unsigned ready,next=40;
    static char drawn[DISPLAY_ROWS][DISPLAY_COLS];
    static const uint8_t setup[]={
        0xae,0xd5,0x80,0xa8,0x3f,0xd3,0x00,0x40,0x8d,0x14,
        0x20,0x02,0xa1,0xc8,0xda,0x12,0x81,0x7f,0xd9,0xf1,
        0xdb,0x40,0xa4,0xa6,0x2e,0xaf
    };
    unsigned row,col,first;
    char wanted[DISPLAY_COLS];
    if ((int32_t)(ms-next)<0) return;
    if (!ready) {
        ready=(unsigned)transfer(0,setup,sizeof setup);
        next=ms+(ready ? 1 : 500);
        if (ready) {
            for (row=0;row<DISPLAY_ROWS;++row) {
                for (col=0;col<DISPLAY_COLS;++col) {
                    if (drawn[row][col]) drawn[row][col]=1;
                }
            }
        }
        return;
    }
#ifdef FULL_SCREEN
    /* The contrast build writes all eight pages, including the blank gaps. */
    {
        uint8_t page[128];
        for(row=0;row<8;++row) {
            uint8_t addr[3]={(uint8_t)(0xb0+row),0,0x10};
            for(col=0;col<128;++col) page[col]=0;
            if(!(row&1)) {
                const char *s=lines[row/2];
                for(col=0;col<DISPLAY_COLS && *s;++col) glyph(*s++,page+6*col);
            }
            if(!transfer(0,addr,3) || !transfer(0x40,page,128)) {ready=0;break;}
        }
        next=ms+(ready ? 200 : 500);
        return;
    }
#else
    for (row=0;row<DISPLAY_ROWS;++row) {
        const char *p=lines[row];
        for (col=0;col<DISPLAY_COLS;++col) wanted[col]=*p ? *p++ : ' ';
        for (first=0;first<DISPLAY_COLS;++first) {
            if (wanted[first]!=(drawn[row][first] ? drawn[row][first] : ' ')) break;
        }
        if (first==DISPLAY_COLS) continue;
        for (col=first+1;col<DISPLAY_COLS;++col) {
            if (wanted[col]==(drawn[row][col] ? drawn[row][col] : ' ')) break;
        }
        ready=(unsigned)draw_run(row,first,col-first,wanted+first);
        if (ready) {
            while (first<col) {drawn[row][first]=wanted[first];++first;}
        }
        next=ms+(ready ? 1 : 500);
        return;
    }
    next=ms+25;
#endif
}
#endif

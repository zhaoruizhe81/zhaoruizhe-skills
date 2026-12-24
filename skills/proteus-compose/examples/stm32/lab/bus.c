#include "lab.h"

#define USART_SR   REG(0x40013800u)
#define USART_DR   REG(0x40013804u)
#define USART_BRR  REG(0x40013808u)
#define USART_CR1  REG(0x4001380Cu)

static unsigned ready(unsigned mask)
{
    unsigned n;
    for (n = 0; n < 2000; ++n) {
        if (USART_SR & mask) return 1;
        delay_us(5);
    }
    return 0;
}

static void serial(void)
{
    unsigned reply;
    REG(0x40021018u) |= 1u << 14;
    mode('A', 9, 0xB);
    mode('A', 10, 4);
    USART_BRR = 833;                 /* PCLK2 = 8 MHz, 9600 baud */
    USART_CR1 = 0x200Cu;             /* UE, TE, RE, 8N1 */
    if (!ready(0x80)) return;
    USART_DR = 0x55;
    if (!ready(0x80)) return;
    USART_DR = 1;
    if (!ready(0x20)) return;
    reply = USART_DR & 255u;
    RESULT(0) = reply;
    if (!ready(0x80)) return;
    USART_DR = reply ^ 255u;
    ready(0x40);
}

static void scl(unsigned bit)
{
    out('B', 6, bit);
    delay_us(3);
}

static void sda(unsigned bit)
{
    out('B', 7, bit);
    delay_us(3);
}

static void start_i2c(void)
{
    sda(1);
    scl(1);
    sda(0);
    scl(0);
}

static unsigned send_i2c(unsigned data)
{
    unsigned mask, ack;
    for (mask = 128; mask; mask >>= 1) {
        sda((data & mask) != 0);
        scl(1);
        scl(0);
    }
    sda(1);
    scl(1);
    ack = !in('B', 7);
    scl(0);
    return ack;
}

static unsigned recv_i2c(unsigned last)
{
    unsigned n, value = 0;
    sda(1);                          /* release the open-drain output */
    for (n = 0; n < 8; ++n) {
        scl(1);
        value = (value << 1) | in('B', 7);
        scl(0);
    }
    sda(last);                       /* ACK, then NACK on the final byte */
    scl(1);
    scl(0);
    return value;
}

static void sensor(void)
{
    unsigned high, low;
    out('B', 6, 1);
    out('B', 7, 1);
    mode('B', 6, 6);
    mode('B', 7, 6);
    start_i2c();
    if (send_i2c(0xA0) && send_i2c(0x12)) {
        start_i2c();
        if (send_i2c(0xA1)) {
            high = recv_i2c(0);
            low = recv_i2c(1);
            RESULT(1) = (high << 8) | low;
        }
    }
    sda(0);
    scl(1);
    sda(1);
}

static unsigned exchange(unsigned value)
{
    unsigned mask, reply = 0;
    for (mask = 128; mask; mask >>= 1) {
        out('A', 7, (value & mask) != 0);
        delay_us(2);
        out('A', 5, 1);
        delay_us(2);
        reply = (reply << 1) | in('A', 6);
        out('A', 5, 0);
        delay_us(2);
    }
    return reply;
}

static void identify(void)
{
    unsigned high, low;
    out('A', 4, 1);
    mode('A', 4, 2);
    mode('A', 5, 2);
    mode('A', 6, 4);
    mode('A', 7, 2);
    out('A', 4, 0);
    high = exchange(0x9F);
    low = exchange(0);
    out('A', 4, 1);
    RESULT(2) = (high << 8) | low;
}

void run(void)
{
    serial();
    sensor();
    identify();
}

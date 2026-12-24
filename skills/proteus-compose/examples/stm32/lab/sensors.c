#include "lab.h"

/* ADC1_IN0 on PA0. PA1 and PA2 have external pull-ups. */
#define ADC_SR       REG(0x40012400u)
#define ADC_CR2      REG(0x40012408u)
#define ADC_SMPR2    REG(0x40012410u)
#define ADC_SQR3     REG(0x40012434u)
#define ADC_DR       REG(0x4001244cu)
#define ADC_ENABLE   ((1u << 20) | (7u << 17) | 1u)
#define INVALID      32768u

static void adc_samples(void)
{
    unsigned i, n;
    REG(0x40021018u) |= 1u << 9;
    mode('A', 0, 0);
    ADC_SMPR2 = 5u; /* 55.5 acquisition + 12.5 conversion cycles at 4 MHz. */
    ADC_SQR3 = 0;
    ADC_CR2 = ADC_ENABLE;
    delay_us(5);
    for (i = 0; i < 4; i++) {
        ADC_CR2 = ADC_ENABLE | (1u << 22);
        for (n = 0; n < 100 && !(ADC_SR & 2u); n++)
            delay_us(2);
        RESULT(i) = n == 100 ? INVALID : ADC_DR;
        if (i < 3)
            delay_us(970);
    }
}

static unsigned ow_reset(void)
{
    unsigned present;
    out('A', 1, 0);
    delay_us(500);
    out('A', 1, 1);
    delay_us(68);
    present = !in('A', 1);
    delay_us(430);
    return present;
}

static void ow_write(unsigned byte)
{
    unsigned i;
    for (i = 0; i < 8; i++, byte >>= 1) {
        out('A', 1, 0);
        delay_us((byte & 1u) ? 5 : 64);
        out('A', 1, 1);
        delay_us((byte & 1u) ? 63 : 6);
    }
}

static unsigned ow_read_bit(void)
{
    unsigned bit;
    out('A', 1, 0);
    delay_us(3);
    out('A', 1, 1);
    delay_us(5);
    bit = in('A', 1);
    delay_us(57);
    return bit;
}

/* Status for either device: 0 valid, 1 absent, 2 timeout, 3 bad check byte. */
static unsigned ds18b20(void)
{
    unsigned i, j, byte, crc = 0, raw = 0;
    if (!ow_reset())
        return 1;
    ow_write(0xccu);
    ow_write(0x44u);
    for (i = 0; !ow_read_bit(); i++) {
        if (i == 16)
            return 2;
        delay_us(50000);
    }
    if (!ow_reset())
        return 1;
    ow_write(0xccu);
    ow_write(0xbeu);
    for (i = 0; i < 9; i++) {
        byte = 0;
        for (j = 0; j < 8; j++)
            byte |= ow_read_bit() << j;
        if (i < 2)
            raw |= byte << (8 * i);
        crc ^= byte;
        for (j = 0; j < 8; j++)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0x8cu : 0u);
    }
    if (crc)
        return 3;
    RESULT(4) = (raw & 0x8000u) ? raw | 0xffff0000u : raw;
    return 0;
}

static unsigned dht_wait(unsigned level)
{
    unsigned n;
    for (n = 0; n < 50; n++) {
        if (in('A', 2) == level)
            return 1;
        delay_us(3);
    }
    return 0;
}

static unsigned dht11(void)
{
    unsigned i, j, frame[5], byte;
    out('A', 2, 0);
    delay_us(19000);
    out('A', 2, 1);
    if (!dht_wait(0))
        return 1;
    if (!dht_wait(1) || !dht_wait(0))
        return 2;
    for (i = 0; i < 5; i++) {
        byte = 0;
        for (j = 0; j < 8; j++) {
            if (!dht_wait(1))
                return 2;
            delay_us(40);
            byte = (byte << 1) | in('A', 2);
            if (!dht_wait(0))
                return 2;
        }
        frame[i] = byte;
    }
    if (!dht_wait(1))
        return 2;
    if (((frame[0] + frame[1] + frame[2] + frame[3]) & 255u) != frame[4])
        return 3;
    RESULT(6) = frame[2];
    RESULT(7) = frame[0];
    return 0;
}

void run(void)
{
    adc_samples();
    out('A', 1, 1);
    out('A', 2, 1);
    mode('A', 1, 6);
    mode('A', 2, 6);
    RESULT(4) = INVALID;
    RESULT(5) = ds18b20();
    RESULT(6) = INVALID;
    RESULT(7) = INVALID;
    RESULT(8) = dht11();
    RESULT(9) = 0xa55au;
}

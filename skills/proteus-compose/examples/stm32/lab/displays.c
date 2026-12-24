#include "lab.h"

/* PB6 = SCL, PB7 = SDA. Both lines have external pull-ups. */
static void bus_level(unsigned pin, unsigned bit)
{
    out('B', pin, bit);
    delay_us(5);
}

static unsigned send_byte(unsigned value)
{
    unsigned mask, nack;
    for (mask = 0x80; mask; mask >>= 1) {
        bus_level(7, (value & mask) != 0);
        bus_level(6, 1);
        bus_level(6, 0);
    }
    bus_level(7, 1); /* Release SDA for the ninth clock. */
    bus_level(6, 1);
    nack = in('B', 7);
    bus_level(6, 0);
    return nack;
}

static unsigned oled_write(const unsigned char *bytes, unsigned count)
{
    unsigned nacks;
    bus_level(7, 0); /* START */
    bus_level(6, 0);
    nacks = send_byte(0x3C << 1);
    while (count--)
        nacks += send_byte(*bytes++);
    bus_level(7, 0);
    bus_level(6, 1);
    bus_level(7, 1); /* STOP */
    return nacks;
}

static void oled_arrow(void)
{
    static const unsigned char setup[] = {
        0x00, 0xAE, 0xA8, 0x3F, 0xDA, 0x12, 0x8D, 0x14, 0x20, 0x02,
        0xA0, 0xC0, 0xA4, 0xA6, 0xB2, 0x0C, 0x13
    };
    /* One page of GDDRAM, D0 at the top. Other columns are untouched. */
    static const unsigned char arrow[] = {
        0x40, 0x80, 0x40, 0x20, 0x10, 0x09, 0x05, 0x03, 0x0F
    };
    static const unsigned char on[] = { 0x00, 0xAF };
    unsigned nacks;

    out('B', 6, 1);
    out('B', 7, 1);
    mode('B', 6, 6); /* GPIO open drain, 2 MHz */
    mode('B', 7, 6);
    delay_us(5);
    nacks = oled_write(setup, sizeof setup);
    nacks += oled_write(arrow, sizeof arrow);
    nacks += oled_write(on, sizeof on);
    RESULT(0) = nacks;
}

/* PA0 = RS, PA1 = E, PA2..PA5 = D4..D7. R/W tied low. */
static void lcd_nibble(unsigned rs, unsigned value)
{
    unsigned i;
    out('A', 0, rs);
    for (i = 0; i < 4; ++i)
        out('A', i + 2, (value >> i) & 1);
    delay_us(2);
    out('A', 1, 1);
    delay_us(2);
    out('A', 1, 0);
    delay_us(2);
}

static void lcd_write(unsigned rs, unsigned value)
{
    lcd_nibble(rs, value >> 4);
    lcd_nibble(rs, value & 15);
    delay_us(!rs && value == 1 ? 2000 : 60);
}

static void lcd_line(unsigned address, const char *text)
{
    lcd_write(0, 0x80 | address);
    while (*text)
        lcd_write(1, *text++);
}

void run(void)
{
    unsigned i;
    for (i = 0; i < 6; ++i) {
        out('A', i, 0);
        mode('A', i, 2);
    }
    delay_us(41000); /* HD44780U, 3.3 V power-up */
    lcd_nibble(0, 3);
    delay_us(4500);
    lcd_nibble(0, 3);
    delay_us(150);
    lcd_nibble(0, 3);
    delay_us(100);
    lcd_nibble(0, 2);
    delay_us(100);
    lcd_write(0, 0x28);
    lcd_write(0, 0x08);
    lcd_write(0, 0x01);
    lcd_write(0, 0x06);
    lcd_write(0, 0x0C);
    lcd_line(0x00, "STM32F103");
    lcd_line(0x40, "LCD 4-bit");
    oled_arrow();
}

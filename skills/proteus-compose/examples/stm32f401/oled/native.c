#include <stdint.h>

#define REG(base, offset) (*(volatile uint32_t *)((base) + (offset)))
#define RCC(offset) REG(0x40023800u, offset)
#define GPIOA(offset) REG(0x40020000u, offset)
#define GPIOB(offset) REG(0x40020400u, offset)
#define ADC1(offset) REG(0x40012000u, offset)
#define TIM3(offset) REG(0x40000400u, offset)
#define USART2(offset) REG(0x40004400u, offset)
#define BIT(n) (1u << (n))

enum {
    LED = BIT(0), SCL = BIT(6), SDA = BIT(7),
    PERIOD = 20000, CENTER = 1500, ADC_MAX = 4095, ADC_TIMEOUT = 4096,
    OLED_PAGES = 8, OLED_COLUMNS = 128, OLED_BOOT_FRAMES = 7,
    GLYPH_COLUMNS = 5, TEXT_ADVANCE = 6
};

static void init(void)
{
    /* Reset clock tree: HSI 16 MHz, all bus prescalers divide by one. */
    RCC(0x30) |= BIT(0) | BIT(1);             /* AHB1ENR: GPIOA, GPIOB */
    RCC(0x40) |= BIT(1) | BIT(17);            /* APB1ENR: TIM3, USART2 */
    RCC(0x44) |= BIT(8);                      /* APB2ENR: ADC1 */
    (void)RCC(0x44);

    GPIOA(0x20) = (GPIOA(0x20) & ~0x0F000F00u) | (2u << 24) | (7u << 8);
    GPIOA(0x00) = (GPIOA(0x00) & ~0x3033u) | (2u << 12) | (2u << 4) | 3u;
    GPIOB(0x18) = SCL | SDA | (LED << 16);    /* Release both I2C lines. */
    GPIOB(0x04) |= SCL | SDA;                 /* OTYPER: open drain. */
    GPIOB(0x0C) = (GPIOB(0x0C) & ~(3u << 8)) | (1u << 8);  /* PB4 pull-up. */
    GPIOB(0x00) = (GPIOB(0x00) & ~0xF303u) | (1u << 14) | (1u << 12) | 1u;

    ADC1(0x10) = 4u;                          /* SMPR2: 84-cycle sample on IN0. */
    ADC1(0x08) = BIT(0);                      /* CR2: ADON. */

    TIM3(0x28) = 15u;                         /* PSC: 1 MHz counter. */
    TIM3(0x2C) = PERIOD - 1u;
    TIM3(0x34) = CENTER;
    TIM3(0x18) = (6u << 4) | BIT(3);          /* PWM mode 1, CCR1 preload. */
    TIM3(0x14) = BIT(0);                      /* EGR: load prescaler and CCR1. */
    TIM3(0x10) = 0u;
    TIM3(0x20) = BIT(0);
    TIM3(0x00) = BIT(7) | BIT(0);

    USART2(0x08) = (16000000u + 4800u) / 9600u;
    USART2(0x0C) = BIT(13) | BIT(3);          /* 8N1, TX only. */
}

static unsigned read_adc(void)
{
    unsigned attempts = ADC_TIMEOUT;
    ADC1(0x00) = 0u;
    ADC1(0x08) |= BIT(30);                    /* Channel 0, one conversion. */
    while (attempts-- != 0u) {
        if (ADC1(0x00) & BIT(1)) return ADC1(0x4C) & ADC_MAX;
    }
    ADC1(0x08) = 0u;
    ADC1(0x08) = BIT(0);
    return ADC_TIMEOUT;
}

typedef enum { BUS_OK, BUS_LOW, ADDR_NACK, CTRL_NACK, BYTE_NACK } BusStatus;

typedef struct {
    unsigned adc;
    unsigned key;
    unsigned width;
} ControlSample;

static void service_controls(ControlSample *sample)
{
    unsigned protect;
    if (!(TIM3(0x10) & BIT(0))) return;
    TIM3(0x10) = 0u;
    sample->adc = read_adc();
    /* The volatile unsigned read avoids a signed one-bit extract in ARMCC5. */
    volatile unsigned inverted = ~GPIOB(0x10);
    sample->key = (inverted >> 4) & 1u;
    protect = sample->key || sample->adc == ADC_TIMEOUT;
    sample->width = protect ? CENTER : 1000u + (sample->adc * 1000u + 2047u) / ADC_MAX;
    TIM3(0x34) = sample->width;
    GPIOB(0x18) = protect ? LED : LED << 16;
}

#define NOP8() do { \
    __nop(); __nop(); __nop(); __nop(); __nop(); __nop(); __nop(); __nop(); \
} while (0)

static void i2c_delay(void)
{
    /* Each phase has 48 core cycles plus GPIO and branch overhead at HSI 16 MHz. */
    NOP8(); NOP8(); NOP8(); NOP8(); NOP8(); NOP8();
}

static BusStatus i2c_write(unsigned value)
{
    unsigned bit;
    BusStatus result;
    for (bit = 0x80u; bit != 0u; bit >>= 1) {
        GPIOB(0x18) = (value & bit) ? SDA : SDA << 16;
        i2c_delay();
        GPIOB(0x18) = SCL;
        i2c_delay();
        if (!(GPIOB(0x10) & SCL)) return BUS_LOW;
        GPIOB(0x18) = SCL << 16;
    }
    GPIOB(0x18) = SDA;
    i2c_delay();
    GPIOB(0x18) = SCL;
    i2c_delay();
    result = !(GPIOB(0x10) & SCL) ? BUS_LOW : (GPIOB(0x10) & SDA) ? BYTE_NACK : BUS_OK;
    GPIOB(0x18) = SCL << 16;
    return result;
}

static BusStatus oled_transfer(unsigned control, const volatile uint8_t *bytes, unsigned count)
{
    BusStatus result;
    GPIOB(0x18) = SCL | SDA;
    i2c_delay();
    if ((GPIOB(0x10) & (SCL | SDA)) != (SCL | SDA)) return BUS_LOW;
    GPIOB(0x18) = SDA << 16;
    i2c_delay();
    GPIOB(0x18) = SCL << 16;
    result = i2c_write(0x78u);                 /* 7-bit address 0x3C, write. */
    if (result == BYTE_NACK) result = ADDR_NACK;
    if (result == BUS_OK) {
        result = i2c_write(control);
        if (result == BYTE_NACK) result = CTRL_NACK;
    }
    while (count-- != 0u && result == BUS_OK) {
        result = i2c_write(*bytes++);
    }
    GPIOB(0x18) = (SCL | SDA) << 16;
    i2c_delay();
    GPIOB(0x18) = SCL;
    i2c_delay();
    GPIOB(0x18) = SDA;
    i2c_delay();
    return result;
}

static const char *bus_status(BusStatus status)
{
    switch (status) {
    case BUS_OK: return "ACK";
    case BUS_LOW: return "BUS_LOW";
    case ADDR_NACK: return "ADDR_NACK";
    case CTRL_NACK: return "CTRL_NACK";
    default: return "BYTE_NACK";
    }
}

static const uint8_t font[][GLYPH_COLUMNS] = {
    {0x3e, 0x51, 0x49, 0x45, 0x3e}, {0x00, 0x42, 0x7f, 0x40, 0x00},
    {0x42, 0x61, 0x51, 0x49, 0x46}, {0x21, 0x41, 0x45, 0x4b, 0x31},
    {0x18, 0x14, 0x12, 0x7f, 0x10}, {0x27, 0x45, 0x45, 0x45, 0x39},
    {0x3c, 0x4a, 0x49, 0x49, 0x30}, {0x01, 0x71, 0x09, 0x05, 0x03},
    {0x36, 0x49, 0x49, 0x49, 0x36}, {0x06, 0x49, 0x49, 0x29, 0x1e},
    {0x7e, 0x11, 0x11, 0x11, 0x7e}, {0x7f, 0x49, 0x49, 0x49, 0x36},
    {0x3e, 0x41, 0x41, 0x41, 0x22}, {0x7f, 0x41, 0x41, 0x22, 0x1c},
    {0x7f, 0x49, 0x49, 0x49, 0x41}, {0x7f, 0x09, 0x09, 0x09, 0x01},
    {0x3e, 0x41, 0x49, 0x49, 0x7a}, {0x7f, 0x08, 0x08, 0x08, 0x7f},
    {0x00, 0x41, 0x7f, 0x41, 0x00}, {0x20, 0x40, 0x41, 0x3f, 0x01},
    {0x7f, 0x08, 0x14, 0x22, 0x41}, {0x7f, 0x40, 0x40, 0x40, 0x40},
    {0x7f, 0x02, 0x0c, 0x02, 0x7f}, {0x7f, 0x04, 0x08, 0x10, 0x7f},
    {0x3e, 0x41, 0x41, 0x41, 0x3e}, {0x7f, 0x09, 0x09, 0x09, 0x06},
    {0x3e, 0x41, 0x51, 0x21, 0x5e}, {0x7f, 0x09, 0x19, 0x29, 0x46},
    {0x46, 0x49, 0x49, 0x49, 0x31}, {0x01, 0x01, 0x7f, 0x01, 0x01},
    {0x3f, 0x40, 0x40, 0x40, 0x3f}, {0x1f, 0x20, 0x40, 0x20, 0x1f},
    {0x3f, 0x40, 0x38, 0x40, 0x3f}, {0x63, 0x14, 0x08, 0x14, 0x63},
    {0x07, 0x08, 0x70, 0x08, 0x07}, {0x61, 0x51, 0x49, 0x45, 0x43}
};

static BusStatus oled_page(unsigned page, const char *text)
{
    static volatile uint8_t pixels[OLED_COLUMNS];
    uint8_t position[3];
    unsigned offset, column;
    BusStatus status;

    /* Reset_Handler bypasses C startup. Clear all bytes on every page write. */
    for (column = 0; column < sizeof pixels; ++column) pixels[column] = 0u;
    for (offset = 0; *text && offset + GLYPH_COLUMNS <= sizeof pixels; offset += TEXT_ADVANCE) {
        unsigned ch = (uint8_t)*text++;
        const uint8_t *glyph;
        if (ch >= '0' && ch <= '9') glyph = font[ch - '0'];
        else if (ch >= 'A' && ch <= 'Z') glyph = font[10u + ch - 'A'];
        else continue;
        for (column = 0; column < GLYPH_COLUMNS; ++column) pixels[offset + column] = glyph[column];
    }

    position[0] = (uint8_t)(0xB0u + page);
    position[1] = 0x00u;
    position[2] = 0x10u;
    status = oled_transfer(0x00u, position, sizeof position);
    if (status != BUS_OK) return status;
    return oled_transfer(0x40u, pixels, sizeof pixels);
}

static BusStatus oled_test(ControlSample *sample)
{
    static const uint8_t init_cmd[] = {
        0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14,
        0x20, 0x02, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x7F, 0xD9, 0xF1,
        0xDB, 0x40, 0xA4, 0xA6, 0x2E
    };
    static const uint8_t display_on[] = {0xAF};
    static const struct { unsigned page; char text[22]; } lines[] = {
        {1u, "F401 OLED ONLINE    A"},
        {4u, "I2C DISPLAY READY   B"},
        {7u, "TEXT ENDS HERE      C"}
    };
    unsigned i;
    BusStatus status = oled_transfer(0x00u, init_cmd, sizeof init_cmd);
    if (status != BUS_OK) return status;
    for (i = 0; i < OLED_PAGES; ++i) {
        status = oled_page(i, "");
        service_controls(sample);
        if (status != BUS_OK) return status;
    }
    for (i = 0; i < sizeof lines / sizeof lines[0]; ++i) {
        status = oled_page(lines[i].page, lines[i].text);
        service_controls(sample);
        if (status != BUS_OK) return status;
    }
    return oled_transfer(0x00u, display_on, sizeof display_on);
}

static char *append(char *out, const char *text)
{
    while (*text) *out++ = *text++;
    return out;
}

static char *decimal4(char *out, unsigned value)
{
    unsigned place;
    for (place = 1000u; place; place /= 10u) {
        *out++ = (char)('0' + value / place);
        value %= place;
    }
    return out;
}

static void report(char *line, unsigned adc, unsigned key, unsigned width, const char *oled)
{
    char *out = append(line, "ADC=");
    out = adc == ADC_TIMEOUT ? append(out, "TIMEOUT") : decimal4(out, adc);
    out = append(out, " KEY=");
    *out++ = (char)('0' + key);
    out = append(out, " PWM_US=");
    out = decimal4(out, width);
    out = append(out, " OLED=");
    out = append(out, oled);
    *append(out, "\r\n") = '\0';
}

void Reset_Handler(void)
{
    char line[64];
    ControlSample sample;
    const char *tx = "F401 NATIVE HSI16\r\n";
    const char *oled = "PENDING";
    unsigned frames = 0;
    unsigned oled_delay = OLED_BOOT_FRAMES;
    unsigned report_pending = 0;
    REG(0xE000ED00u, 0x08) = 0x08000000u;    /* VTOR */
    init();
    for (;;) {
        while (!(TIM3(0x10) & BIT(0))) {
            if (*tx && (USART2(0x00) & BIT(7))) USART2(0x04) = (uint8_t)*tx++;
        }
        service_controls(&sample);
        if (oled_delay && --oled_delay == 0u) {
            oled = bus_status(oled_test(&sample));
            report_pending = 1u;
        }
        if (++frames == 25u) {
            frames = 0u;
            report_pending = 1u;
        }
        if (report_pending && !*tx) {
            report(line, sample.adc, sample.key, sample.width, oled);
            tx = line;
            report_pending = 0u;
        }
    }
}

static void fault(void)
{
    for (;;) { __nop(); }
}

typedef void (*Handler)(void);
__attribute__((section("RESET"), used))
const struct {
    uint32_t stack_top;
    Handler core[15];
} vectors = {
    0x20010000u,
    { Reset_Handler, fault, fault, fault, fault, fault, 0, 0, 0, 0,
      fault, fault, 0, fault, fault }
};

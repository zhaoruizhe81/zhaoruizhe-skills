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
    OLED_LAST_STEP = 17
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

static void i2c_delay(void)
{
    /* Six microseconds minimum, using only core cycles and no tick interrupt. */
    unsigned count = 24;
    while (count-- != 0u) { __nop(); __nop(); __nop(); __nop(); }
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

static BusStatus oled_transfer(unsigned control, const uint8_t *bytes, unsigned count)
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

static BusStatus oled_test_step(unsigned step)
{
    static const uint8_t init_cmd[] = {
        0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14,
        0x20, 0x02, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0x7F, 0xD9, 0xF1,
        0xDB, 0x40, 0xA4, 0xA6, 0x2E
    };
    static const uint8_t display_on[] = {0xAF};
    uint8_t pixels[64];
    uint8_t position[3];
    unsigned page, half, column;
    BusStatus status;

    if (step == 0u) return oled_transfer(0x00u, init_cmd, sizeof init_cmd);
    if (step == OLED_LAST_STEP) return oled_transfer(0x00u, display_on, sizeof display_on);
    page = (step - 1u) / 2u;
    half = ((step - 1u) % 2u) * 64u;
    position[0] = (uint8_t)(0xB0u + page);
    position[1] = 0x00u;
    position[2] = (uint8_t)(0x10u | (half >> 4));
    status = oled_transfer(0x00u, position, sizeof position);
    if (status != BUS_OK) return status;
    /* Limit each update to half a page so the protection input is sampled between bursts. */
    for (column = 0; column < sizeof pixels; ++column) {
        unsigned x = half + column;
        pixels[column] = page >= 2u && page < 6u && x >= 32u && x < 96u
            && ((page ^ (x / 8u)) & 1u) ? 0xFFu : 0u;
    }
    return oled_transfer(0x40u, pixels, sizeof pixels);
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
    const char *tx = "F401 NATIVE HSI16\r\n";
    const char *oled = "PENDING";
    unsigned frames = 0;
    unsigned oled_delay = 5;
    unsigned oled_step = 0;
    REG(0xE000ED00u, 0x08) = 0x08000000u;    /* VTOR */
    init();
    for (;;) {
        unsigned adc, key, protect, width;
        while (!(TIM3(0x10) & BIT(0))) {
            if (*tx && (USART2(0x00) & BIT(7))) USART2(0x04) = (uint8_t)*tx++;
        }
        TIM3(0x10) = 0u;
        adc = read_adc();
        /* Keep the active-low read unsigned. ARMCC5 folds a zero test into
           a signed one-bit extract that misreads the released key in VSM. */
        volatile unsigned inverted = ~GPIOB(0x10);
        key = (inverted >> 4) & 1u;
        protect = key || adc == ADC_TIMEOUT;
        width = protect ? CENTER : 1000u + (adc * 1000u + 2047u) / ADC_MAX;
        TIM3(0x34) = width;
        GPIOB(0x18) = protect ? LED : LED << 16;
        if (oled_delay) {
            --oled_delay;
        } else if (oled_step <= OLED_LAST_STEP) {
            BusStatus status = oled_test_step(oled_step++);
            if (status != BUS_OK || oled_step > OLED_LAST_STEP) {
                oled = bus_status(status);
                oled_step = OLED_LAST_STEP + 1u;
            }
        }
        if (++frames == 25u) {
            frames = 0u;
            if (!*tx) {
                report(line, adc, key, width, oled);
                tx = line;
            }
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

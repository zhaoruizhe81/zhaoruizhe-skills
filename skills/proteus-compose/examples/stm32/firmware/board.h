#ifndef STM32F103C8_BOARD_H
#define STM32F103C8_BOARD_H

#define REG32(addr)     (*(volatile unsigned *)(addr))
#define RCC_APB2ENR     REG32(0x40021018u)
#define GPIOA_CRL       REG32(0x40010800u)
#define GPIOA_IDR       REG32(0x40010808u)
#define GPIOA_BSRR      REG32(0x40010810u)
#define GPIOC_CRH       REG32(0x40011004u)
#define GPIOC_BSRR      REG32(0x40011010u)

#define IOPAEN          (1u << 2)
#define IOPCEN          (1u << 4)
#define PA0             (1u << 0)
#define LED_OFF         (1u << 13)       /* BSRR sets PC13 high. */
#define LED_ON          (1u << (13 + 16))

void run(void);

static __inline void sample_every(unsigned cycles)
{
    REG32(0xe000e014u) = cycles - 1u;
    REG32(0xe000e018u) = 0;
    REG32(0xe000e010u) = 7u; /* HCLK, SysTick interrupt, enable */
    for (;;) { __wfi(); }
}

#endif

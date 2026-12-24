#include "board.h"

#define RCC_CR          REG32(0x40021000u)
#define RCC_CFGR        REG32(0x40021004u)
#define HSEON           (1u << 16)
#define HSERDY          (1u << 17)
#define SW_MASK         3u
#define SW_HSE          1u
#define SWS_MASK        (3u << 2)
#define SWS_HSE         (1u << 2)

void start_hse(void)
{
    /* Reset leaves HSE bypass off. Keep PC13 high until both checks pass. */
    RCC_CR |= HSEON;
    while (!(RCC_CR & HSERDY)) {}
    RCC_CFGR = (RCC_CFGR & ~SW_MASK) | SW_HSE;
    while ((RCC_CFGR & SWS_MASK) != SWS_HSE) {}
    run(); /* Original blink.c with HCLK now supplied by the 8 MHz crystal. */
}

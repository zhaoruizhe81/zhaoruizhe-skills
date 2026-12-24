#include "board.h"

#define HCLK_HZ         8000000u

void SysTick_Handler(void)
{
    REG32(0x4001100cu) ^= (1u << 13); /* Toggle GPIOC.ODR13. */
}

void run(void)
{
    sample_every(HCLK_HZ / 4u);
}

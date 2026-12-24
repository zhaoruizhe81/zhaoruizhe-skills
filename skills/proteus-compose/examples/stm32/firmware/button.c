#include "board.h"

void SysTick_Handler(void)
{
    GPIOC_BSRR = (GPIOA_IDR & PA0) ? LED_OFF : LED_ON;
}

void run(void)
{
    RCC_APB2ENR |= IOPAEN;
    (void)RCC_APB2ENR;
    GPIOA_CRL = (GPIOA_CRL & ~0xfu) | 0x4u; /* External digital PULLUP provides the idle high. */
    sample_every(80000u); /* 10 ms at 8 MHz */
}

#include "lab.h"

void SysTick_Handler(void)
{
    SysTick->CTRL = 0;
}

/* HSI, HCLK and both PCLKs stay at the 16 MHz reset frequency. */
void delay_us(unsigned us)
{
    unsigned cycles = us * (HSI_HZ / 1000000u);
    if (us < 100u) {
        unsigned start = DWT->CYCCNT;
        while (DWT->CYCCNT - start < cycles) {}
    } else {
        start_systick(cycles);
        __WFI();
    }
}

void Reset_Handler(void)
{
    SCB->VTOR = FLASH_BASE;
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN | RCC_AHB1ENR_GPIOCEN;
    (void)RCC->AHB1ENR;
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    run();
    for (;;) { __WFI(); }
}

typedef void (*Handler)(void);
__attribute__((section("RESET"), used))
const struct { uint32_t sp; Handler core[15]; } vectors = {
    0x20010000u,
    { Reset_Handler, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, SysTick_Handler }
};

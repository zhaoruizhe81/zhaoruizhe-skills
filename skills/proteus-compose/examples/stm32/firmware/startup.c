#include "board.h"

void Reset_Handler(void)
{
    /* Keep the reset clock (HSI, 8 MHz) and preload the inactive LED level. */
    RCC_APB2ENR |= IOPCEN;
    (void)RCC_APB2ENR;
    GPIOC_BSRR = LED_OFF;
    GPIOC_CRH = (GPIOC_CRH & ~(0xfu << 20)) | (0x2u << 20); /* 2 MHz push-pull */
    run();
    for (;;) {}
}

static void fault(void)
{
    for (;;) {}
}

/* SysTick wakes the core for one sample or one output update. */
extern void SysTick_Handler(void);
typedef void (*Handler)(void);
__attribute__((section("RESET"), used))
const struct {
    unsigned initial_sp;
    Handler core[15];
} vectors = {
    0x20005000u,
    { Reset_Handler, fault, fault, fault, fault, fault, 0, 0, 0, 0,
      fault, fault, 0, fault, SysTick_Handler }
};

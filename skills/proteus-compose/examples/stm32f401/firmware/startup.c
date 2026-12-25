#include "board.h"

void Reset_Handler(void)
{
    SCB->VTOR = FLASH_BASE;
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOCEN;
    (void)RCC->AHB1ENR;
    GPIOC->BSRR = LED_OFF;  /* Set the latch before enabling the output driver. */
    GPIOC->MODER = (GPIOC->MODER & ~GPIO_MODER_MODER13) | GPIO_MODER_MODER13_0;
    run();
    for (;;) { __WFI(); }
}

static void fault(void)
{
    PROBE.error = __get_IPSR();
    PROBE.stage = 0xffffffffu;
    for (;;) { __WFI(); }
}

__weak void EXTI0_IRQHandler(void) { fault(); }

/* Only EXTI0 (IRQ 6) can be enabled by these programs. */
typedef void (*Handler)(void);
__attribute__((section("RESET"), used))
const struct {
    uint32_t initial_sp;
    Handler core[15];
    Handler irq[7];
} vectors = {
    0x20010000u,
    { Reset_Handler, fault, fault, fault, fault, fault, 0, 0, 0, 0,
      fault, fault, 0, fault, SysTick_Handler },
    { fault, fault, fault, fault, fault, fault, EXTI0_IRQHandler }
};

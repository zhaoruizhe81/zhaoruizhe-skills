#include "board.h"

void SysTick_Handler(void)
{
    GPIOC->BSRR = (GPIOA->IDR & GPIO_IDR_ID0) ? LED_OFF : LED_ON;
}

void run(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN;
    (void)RCC->AHB1ENR;
    GPIOA->MODER &= ~GPIO_MODER_MODER0;
    GPIOA->PUPDR &= ~GPIO_PUPDR_PUPD0;  /* PA0 has an external pull-up. */
    start_systick(HSI_HZ / 100u);
}

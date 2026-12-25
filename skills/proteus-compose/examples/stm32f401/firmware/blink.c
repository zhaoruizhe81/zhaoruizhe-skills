#include "board.h"

void SysTick_Handler(void)
{
    GPIOC->ODR ^= GPIO_ODR_OD13;
}

void run(void)
{
    start_systick(HSI_HZ / 4u);
}

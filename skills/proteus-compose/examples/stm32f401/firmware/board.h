#ifndef F401_BOARD_H
#define F401_BOARD_H

#include "stm32f4xx.h"

#if !defined(__TARGET_CPU_CORTEX_M4) || !defined(__TARGET_FPU_NONE) || __FPU_USED
#error Select Cortex-M4 and --fpu=none in ARMCC5
#endif

#define HSI_HZ 16000000u
#define LED_OFF GPIO_BSRR_BS13
#define LED_ON  GPIO_BSRR_BR13

/* Explicit stores only. No C runtime or zero-initialized data sections. */
typedef struct {
    uint32_t stage, error, hclk, pclk1, pclk2, ticks, edges, wait_ticks;
} Probe;
#define PROBE (*(volatile Probe *)0x20000100u)

void run(void);
void SysTick_Handler(void);
void EXTI0_IRQHandler(void);

static __inline void start_systick(uint32_t cycles)
{
    SysTick->LOAD = cycles - 1u;
    SysTick->VAL = 0;
    SysTick->CTRL = SysTick_CTRL_CLKSOURCE_Msk | SysTick_CTRL_TICKINT_Msk | SysTick_CTRL_ENABLE_Msk;
}

#endif

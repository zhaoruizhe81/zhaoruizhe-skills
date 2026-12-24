#include "stm32f1xx.h"

extern uint32_t Load$$RW_DATA$$Base[], Image$$RW_DATA$$Base[], Image$$RW_DATA$$Limit[];
extern uint32_t Image$$ZI_DATA$$ZI$$Base[], Image$$ZI_DATA$$ZI$$Limit[];
extern void run(void);
extern void Unexpected_Handler(void);
extern void SysTick_Handler(void);
extern void EXTI0_IRQHandler(void);
extern void TIM2_IRQHandler(void);

void Reset_Handler(void)
{
    /* The linker keeps RW initializers uncompressed at the end of Flash. */
    const uint32_t *src = Load$$RW_DATA$$Base;
    volatile uint32_t *dst = Image$$RW_DATA$$Base;
    while (dst < Image$$RW_DATA$$Limit) {
        *dst++ = *src++;
    }
    dst = Image$$ZI_DATA$$ZI$$Base;
    while (dst < Image$$ZI_DATA$$ZI$$Limit) {
        *dst++ = 0U;
    }
    SystemInit();
    run();
    Unexpected_Handler();
}

typedef void (*Handler)(void);
#define U Unexpected_Handler
__attribute__((section("RESET"), used))
const struct {
    uint32_t initial_sp;
    Handler core[15];
    Handler irq[43];
} vectors = {
    0x20005000U,
    { Reset_Handler, U, U, U, U, U, 0, 0, 0, 0, U, U, 0, U, SysTick_Handler },
    {
        U, U, U, U, U, U, EXTI0_IRQHandler, U, /* 0..7 */
        U, U, U, U, U, U, U, U,                /* 8..15 */
        U, U, U, U, U, U, U, U,                /* 16..23 */
        U, U, U, U, TIM2_IRQHandler, U, U, U,  /* 24..31 */
        U, U, U, U, U, U, U, U,                /* 32..39 */
        U, U, U                                 /* 40..42 */
    }
};

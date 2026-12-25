#include "board.h"

#if HSE_MHZ != 8 && HSE_MHZ != 25
#error HSE_MHZ must match the 8 MHz or 25 MHz crystal
#endif

enum { WAIT_HSE = 2, WAIT_PLL = 3, SWITCH_CLOCK = 4, RUNNING = 8 };
#define HCLK_HZ 84000000u

void SysTick_Handler(void)
{
    if (PROBE.stage != RUNNING) {
        PROBE.wait_ticks++;
    } else if (++PROBE.ticks % 10u == 0u) {
        GPIOC->ODR ^= GPIO_ODR_OD13;
    }
}

void EXTI0_IRQHandler(void)
{
    if (EXTI->PR & EXTI_PR_PR0) {
        EXTI->PR = EXTI_PR_PR0;  /* Write one to clear. */
        GPIOB->ODR ^= GPIO_ODR_OD0;
        PROBE.edges++;
    }
}

static void fail(uint32_t code)
{
    SysTick->CTRL = 0;
    PROBE.error = code;
    PROBE.stage |= 0x80000000u;
    for (;;) { __WFI(); }
}

static void wait_for(volatile uint32_t *reg, uint32_t mask, uint32_t value, uint32_t limit)
{
    uint32_t start = PROBE.wait_ticks;
    while ((*reg & mask) != value) {
        if (PROBE.wait_ticks - start >= limit) { fail(3); }
        __WFI();
    }
}

static void clock_init(void)
{
    PROBE.stage = WAIT_HSE;
    RCC->CR |= RCC_CR_HSEON;
    start_systick(HSI_HZ / 1000u);
    wait_for(&RCC->CR, RCC_CR_HSERDY, RCC_CR_HSERDY, 100u);

    PROBE.stage = WAIT_PLL;
    RCC->APB1ENR |= RCC_APB1ENR_PWREN;
    (void)RCC->APB1ENR;
    PWR->CR = (PWR->CR & ~PWR_CR_VOS) | PWR_CR_VOS_1;  /* Scale 2 before PLLON. */
    (void)PWR->CR;

    /* 1 MHz input, 336 MHz VCO, /4 for SYSCLK, /7 for PLL48CLK. */
    RCC->PLLCFGR = (RCC->PLLCFGR & ~(RCC_PLLCFGR_PLLM | RCC_PLLCFGR_PLLN | RCC_PLLCFGR_PLLP |
                                     RCC_PLLCFGR_PLLSRC | RCC_PLLCFGR_PLLQ)) |
                   RCC_PLLCFGR_PLLSRC_HSE | HSE_MHZ | (336u << RCC_PLLCFGR_PLLN_Pos) |
                   RCC_PLLCFGR_PLLP_0 | (7u << RCC_PLLCFGR_PLLQ_Pos);
    RCC->CR |= RCC_CR_PLLON;
    wait_for(&RCC->CR, RCC_CR_PLLRDY, RCC_CR_PLLRDY, 10u);

    PROBE.stage = SWITCH_CLOCK;
    FLASH->ACR = FLASH_ACR_ICEN | FLASH_ACR_DCEN | FLASH_ACR_LATENCY_2WS;  /* 3.3 V */
    if ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_2WS) { fail(1); }
    RCC->CFGR = RCC_CFGR_PPRE1_DIV2;
    RCC->CFGR |= RCC_CFGR_SW_PLL;
    wait_for(&RCC->CFGR, RCC_CFGR_SWS, RCC_CFGR_SWS_PLL, 10u);
    SysTick->CTRL = 0;
    SCB->ICSR = SCB_ICSR_PENDSTCLR_Msk;
    PROBE.hclk = HCLK_HZ;
    PROBE.pclk1 = HCLK_HZ / 2u;
    PROBE.pclk2 = HCLK_HZ;
}

static void pins_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN;
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;
    GPIOB->BSRR = GPIO_BSRR_BR0;
    GPIOB->MODER = (GPIOB->MODER & ~GPIO_MODER_MODER0) | GPIO_MODER_MODER0_0;
    GPIOA->PUPDR = (GPIOA->PUPDR & ~GPIO_PUPDR_PUPD0) | GPIO_PUPDR_PUPD0_0;
    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~GPIO_AFRL_AFSEL1) | GPIO_AFRL_AFSEL1_0;
    GPIOA->MODER = (GPIOA->MODER & ~(GPIO_MODER_MODER0 | GPIO_MODER_MODER1)) | GPIO_MODER_MODER1_1;

    SYSCFG->EXTICR[0] &= ~SYSCFG_EXTICR1_EXTI0;
    EXTI->RTSR &= ~EXTI_RTSR_TR0;
    EXTI->FTSR |= EXTI_FTSR_TR0;
    EXTI->PR = EXTI_PR_PR0;
    EXTI->IMR |= EXTI_IMR_MR0;
    NVIC_EnableIRQ(EXTI0_IRQn);
}

static void pwm_init(void)
{
    RCC->APB1ENR |= RCC_APB1ENR_TIM2EN;
    (void)RCC->APB1ENR;
    TIM2->CR1 = TIM_CR1_ARPE;
    TIM2->PSC = 83u;  /* TIM2 clock = 2 * PCLK1 = 84 MHz. */
    TIM2->ARR = 999u;
    TIM2->CCMR1 = TIM_CCMR1_OC2PE | TIM_CCMR1_OC2M_2 | TIM_CCMR1_OC2M_1;
    TIM2->CCR2 = 250u;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->SR = 0;
    TIM2->CCER = TIM_CCER_CC2E;
    TIM2->CR1 |= TIM_CR1_CEN;
}

void run(void)
{
    PROBE.error = 0;
    PROBE.hclk = PROBE.pclk1 = PROBE.pclk2 = HSI_HZ;
    PROBE.ticks = PROBE.edges = PROBE.wait_ticks = 0;
    NVIC_SetPriority(SysTick_IRQn, 15u);
    clock_init();
    pins_init();
    pwm_init();
    PROBE.stage = RUNNING;
    start_systick(HCLK_HZ / 1000u);
}

#include "stm32f1xx_hal.h"

enum { RUNNING = 8 };

/* The scatter file places this record first in zero-initialized RAM. */
__attribute__((section("TRACE"), zero_init))
volatile struct {
    uint32_t stage, error, hclk, pclk1, pclk2;
    uint32_t ticks, edges, updates, start_tick, hal_version;
} probe;

static TIM_HandleTypeDef tim2;

static void check(HAL_StatusTypeDef status)
{
    if (status != HAL_OK) {
        probe.error = status;
        probe.stage |= 0x80000000U;
        for (;;) { __WFI(); }
    }
}

void Unexpected_Handler(void)
{
    probe.error = __get_IPSR();
    probe.stage = 0xffffffffU;
    for (;;) { __WFI(); }
}

void SysTick_Handler(void)
{
    HAL_IncTick();
    probe.ticks = HAL_GetTick();
    if (probe.stage == RUNNING) {
        HAL_GPIO_TogglePin(GPIOC, GPIO_PIN_13);
    }
}

void EXTI0_IRQHandler(void)
{
    HAL_GPIO_EXTI_IRQHandler(GPIO_PIN_0);
}

void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
    if (pin == GPIO_PIN_0) {
        HAL_GPIO_TogglePin(GPIOB, GPIO_PIN_0);
        probe.edges++;
    }
}

void TIM2_IRQHandler(void)
{
    if (__HAL_TIM_GET_FLAG(&tim2, TIM_FLAG_UPDATE)) {
        __HAL_TIM_CLEAR_IT(&tim2, TIM_IT_UPDATE);
        HAL_GPIO_TogglePin(GPIOB, GPIO_PIN_1);
        probe.updates++;
    }
}

__attribute__((noinline)) void SystemClock_Config(void)
{
    static RCC_OscInitTypeDef osc;
    RCC_ClkInitTypeDef clocks;
    uint32_t latency;

    probe.stage = 2;
#if USE_HSE_PLL
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState = RCC_HSE_ON;
    osc.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLMUL = RCC_PLL_MUL9;
    clocks.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    latency = FLASH_LATENCY_2;
#else
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSI;
    osc.HSIState = RCC_HSI_ON;
    osc.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
    osc.PLL.PLLState = RCC_PLL_NONE;
    clocks.SYSCLKSource = RCC_SYSCLKSOURCE_HSI;
    latency = FLASH_LATENCY_0;
#endif
    check(HAL_RCC_OscConfig(&osc));
    probe.stage = 3;
    clocks.ClockType = RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK |
                       RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    clocks.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clocks.APB1CLKDivider = RCC_HCLK_DIV2;
    clocks.APB2CLKDivider = RCC_HCLK_DIV1;
    check(HAL_RCC_ClockConfig(&clocks, latency));
    probe.hclk = HAL_RCC_GetHCLKFreq();
    probe.pclk1 = HAL_RCC_GetPCLK1Freq();
    probe.pclk2 = HAL_RCC_GetPCLK2Freq();
}

static void pins_init(void)
{
    GPIO_InitTypeDef pin;
    __HAL_RCC_AFIO_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();

    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0 | GPIO_PIN_1, GPIO_PIN_RESET);
    pin.Mode = GPIO_MODE_OUTPUT_PP;
    pin.Pull = GPIO_NOPULL;
    pin.Speed = GPIO_SPEED_FREQ_LOW;
    pin.Pin = GPIO_PIN_13;
    HAL_GPIO_Init(GPIOC, &pin);
    pin.Pin = GPIO_PIN_0 | GPIO_PIN_1;
    HAL_GPIO_Init(GPIOB, &pin);
    pin.Pin = GPIO_PIN_1;
    pin.Mode = GPIO_MODE_AF_PP;
    HAL_GPIO_Init(GPIOA, &pin);
    pin.Pin = GPIO_PIN_0;
    pin.Mode = GPIO_MODE_IT_FALLING;
    pin.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &pin);
    __HAL_GPIO_EXTI_CLEAR_IT(GPIO_PIN_0);
    HAL_NVIC_SetPriority(EXTI0_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(EXTI0_IRQn);
}

static void pwm_init(void)
{
    static TIM_OC_InitTypeDef channel;
    probe.stage = 5;
    __HAL_RCC_TIM2_CLK_ENABLE();
    tim2.Instance = TIM2;
    tim2.Init.Prescaler = 7;
    tim2.Init.CounterMode = TIM_COUNTERMODE_UP;
    tim2.Init.Period = 999;
    tim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    tim2.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    check(HAL_TIM_PWM_Init(&tim2));
    probe.stage = 6;
    channel.OCMode = TIM_OCMODE_PWM1;
    channel.Pulse = 250;
    channel.OCPolarity = TIM_OCPOLARITY_HIGH;
    channel.OCFastMode = TIM_OCFAST_DISABLE;
    check(HAL_TIM_PWM_ConfigChannel(&tim2, &channel, TIM_CHANNEL_2));
    /* Latch ARR, PSC and CCR2 together. UG must not count as overflow. */
    TIM2->EGR = TIM_EGR_UG;
    __HAL_TIM_CLEAR_IT(&tim2, TIM_IT_UPDATE);
    HAL_NVIC_SetPriority(TIM2_IRQn, 2, 0);
    HAL_NVIC_EnableIRQ(TIM2_IRQn);
    __HAL_TIM_ENABLE_IT(&tim2, TIM_IT_UPDATE);
    probe.stage = 7;
    check(HAL_TIM_PWM_Start(&tim2, TIM_CHANNEL_2));
}

void run(void)
{
    probe.stage = 1;
    check(HAL_Init());
    probe.hal_version = HAL_GetHalVersion();
    SystemClock_Config();
    probe.stage = 4;
    pins_init();
    pwm_init();
    __disable_irq();
    probe.start_tick = HAL_GetTick();
    probe.stage = RUNNING;
    __enable_irq();
    for (;;) { __WFI(); }
}

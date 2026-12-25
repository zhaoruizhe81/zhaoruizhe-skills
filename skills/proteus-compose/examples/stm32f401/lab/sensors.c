#include "lab.h"

#define INVALID 32768u

static void adc_samples(void)
{
    unsigned i, n;
    RCC->APB2ENR |= RCC_APB2ENR_ADC1EN;
    (void)RCC->APB2ENR;
    GPIOA->PUPDR &= ~GPIO_PUPDR_PUPD0;
    GPIOA->MODER |= GPIO_MODER_MODER0;
    /* PA0 / ADC1_IN0, PCLK2 / 4 = 4 MHz, 56 + 12 cycles per conversion. */
    ADC1_COMMON->CCR = ADC_CCR_ADCPRE_0;
    ADC1->SMPR2 = ADC_SMPR2_SMP0_0 | ADC_SMPR2_SMP0_1;
    ADC1->SQR3 = 0;
    ADC1->CR2 = ADC_CR2_ADON;
    delay_us(5);
    for (i = 0; i < 4; ++i) {
        ADC1->CR2 = ADC_CR2_ADON | ADC_CR2_SWSTART;
        for (n = 0; n < 100 && !(ADC1->SR & ADC_SR_EOC); ++n)
            delay_us(2);
        RESULT(i) = n == 100 ? INVALID : ADC1->DR;
        if (i < 3) delay_us(970);
    }
}

/* DS18B20, DHT11 and run() from ../../stm32/lab/sensors.c. */
#include "sensors_common.inc"

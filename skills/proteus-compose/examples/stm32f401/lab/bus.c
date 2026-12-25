#include "lab.h"

static unsigned ready(unsigned mask)
{
    unsigned n;
    for (n = 0; n < 2000; ++n) {
        if (USART1->SR & mask) return 1;
        delay_us(5);
    }
    return 0;
}

static void serial(void)
{
    unsigned reply;
    RCC->APB2ENR |= RCC_APB2ENR_USART1EN;
    (void)RCC->APB2ENR;
    /* AFRH fields for PA9 (TX) and PA10 (RX), both AF7. */
    GPIOA->AFR[1] = (GPIOA->AFR[1] & ~(0xffu << 4)) | (0x77u << 4);
    GPIOA->MODER = (GPIOA->MODER & ~(GPIO_MODER_MODER9 | GPIO_MODER_MODER10))
                 | GPIO_MODER_MODER9_1 | GPIO_MODER_MODER10_1;
    USART1->BRR = (HSI_HZ + 4800u) / 9600u;
    USART1->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE;
    if (!ready(USART_SR_TXE)) return;
    USART1->DR = 0x55;
    if (!ready(USART_SR_TXE)) return;
    USART1->DR = 1;
    if (!ready(USART_SR_RXNE)) return;
    reply = USART1->DR & 255u;
    RESULT(0) = reply;
    if (!ready(USART_SR_TXE)) return;
    USART1->DR = reply ^ 255u;
    ready(USART_SR_TC);
}

/* Software I2C, SPI and run() from ../../stm32/lab/bus.c. */
#include "bus_common.inc"

#ifndef F401_LAB_H
#define F401_LAB_H

#include "board.h"

#define RESULT(index) (*(volatile uint32_t *)(0x20000100u + (index) * 4u))

static __inline GPIO_TypeDef *gpio(char bank)
{
    return (GPIO_TypeDef *)(GPIOA_BASE + (bank - 'A') * (GPIOB_BASE - GPIOA_BASE));
}

/* Shared apps request 2 = push-pull, 6 = open drain, 4 = input or
   8 = input with the pull direction preselected in the output latch. */
static __inline void mode(char bank, unsigned pin, unsigned request)
{
    GPIO_TypeDef *port = gpio(bank);
    unsigned bit = 1u << pin, shift = 2u * pin, pull = 0;
    unsigned output = request == 2 || request == 6;
    if (request == 8)
        pull = (port->ODR & bit) ? 1u : 2u;
    port->OTYPER = (port->OTYPER & ~bit) | (request == 6 ? bit : 0u);
    port->PUPDR = (port->PUPDR & ~(3u << shift)) | (pull << shift);
    port->MODER = (port->MODER & ~(3u << shift)) | (output << shift);
}

static __inline void out(char bank, unsigned pin, unsigned bit)
{
    gpio(bank)->BSRR = 1u << (bit ? pin : pin + 16u);
}

static __inline unsigned in(char bank, unsigned pin)
{
    return (gpio(bank)->IDR >> pin) & 1u;
}

void delay_us(unsigned us);

#endif

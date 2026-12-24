#ifndef PRQ_LAB_H
#define PRQ_LAB_H
#include <stdint.h>
#define REG(address) (*(volatile uint32_t *)(address))
#define RESULT(index) REG(0x20000100u + (index)*4u)
#define GPIO(port) (0x40010800u + ((port)-'A')*0x400u)
static __inline void mode(char port, unsigned pin, unsigned nibble) {
    unsigned reg = GPIO(port) + (pin / 8u)*4u, shift = (pin % 8u)*4u;
    REG(reg) = (REG(reg) & ~(15u << shift)) | (nibble << shift);
}
static __inline void out(char port, unsigned pin, unsigned bit) {
    REG(GPIO(port) + 16u) = 1u << (bit ? pin : pin+16u);
}
static __inline unsigned in(char port, unsigned pin) {
    return (REG(GPIO(port)+8u) >> pin) & 1u;
}
void delay_us(unsigned us);
void run(void);
#endif

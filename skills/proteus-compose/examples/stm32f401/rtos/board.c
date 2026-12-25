#include <stdint.h>
#define REG(a) (*(volatile uint32_t *)(a))
#define BSRR REG(0x40020418u)

void mark(unsigned pin, unsigned value)
{
    BSRR = (value ? 1u : 65536u) << pin;
}

void fail(unsigned code)
{
    mark(7, 1);
    BSRR = code & 31u;
    for (;;) {}
}

void Trap(void) { fail(31); }

#ifdef CORE_PROBE
static volatile unsigned ticks;
void SysTick_Handler(void) { mark(2, ++ticks & 1u); }
void SVC_Handler(void) { mark(1, 1); }
void PendSV_Handler(void) { mark(3, 1); }
#else
extern void start_demo(void);
#endif

int main(void)
{
    REG(0x40023830u) |= 2u;
    (void)REG(0x40023830u);
    REG(0x40020400u) = (REG(0x40020400u) & 0xffff0000u) | 0x5555u;
    BSRR = 0xff0000u;
#ifdef CORE_PROBE
    REG(0xe000ed20u) = 0xffff0000u;
    REG(0xe000e014u) = 15999u;
    REG(0xe000e018u) = 0u;
    REG(0xe000e010u) = 7u;
    while (ticks < 2u) {}
    mark(0, 1);
    __asm { svc 0 }
    while (ticks < 4u) {}
    REG(0xe000ed04u) = 1u << 28;
    while (ticks < 6u) {}
    mark(4, 1);
    for (;;) {}
#else
#ifdef SET_SVC_PRIORITY
    REG(0xe000ed1cu) = 0u;
#endif
    start_demo();
    fail(30);
    return 0;
#endif
}

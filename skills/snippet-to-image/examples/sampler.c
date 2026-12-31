#include <stdint.h>
#include "board.h"

volatile uint8_t samples[8];
volatile uint32_t index;

int main(void) {
    Board_Init();
    while (1) {
        if (index < sizeof(samples)) {
            samples[index] = Read_Byte();
            index++;
        }
    }
}

#include <stdint.h>

volatile uint32_t motor_speed = 0;
volatile uint32_t heartbeat[2];
volatile uint32_t increment = 1;

int main(void)
{
    for (;;) {
        heartbeat[0] += increment;
        motor_speed = heartbeat[0] & 0xffU; /* Debug signal, no motor output. */
    }
}

void core1_main(void)
{
    for (;;) heartbeat[1] += increment;
}

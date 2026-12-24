#include "board.h"

int main(void)
{
    output(LED_PORT, LED_PIN);
    const uint32 half_period = TIMER_HZ / 2;
    for (;;) {
        delay_ticks(half_period);
        IfxPort_togglePin(LED_PORT, LED_PIN);
    }
}

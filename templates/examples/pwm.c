#include "board.h"

/* STM-paced software PWM for a scope or LED. Not for motor control. */
volatile uint32 duty_percent = 25;

int main(void)
{
    output(PWM_PORT, PWM_PIN);
    const uint32 period = TIMER_HZ / 1000;
    uint32 start = now();
    for (;;) {
        uint32 duty = duty_percent;
        uint32 high = duty < 100 ? period * duty / 100 : period;
        if (high) IfxPort_setPinHigh(PWM_PORT, PWM_PIN);
        while ((uint32)(now() - start) < high) {}
        if (high < period) IfxPort_setPinLow(PWM_PORT, PWM_PIN);
        while ((uint32)(now() - start) < period) {}
        start += period;
    }
}

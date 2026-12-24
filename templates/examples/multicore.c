#include "board.h"

/* Single writer per word, uncached global DSPR addresses on both cores. */
volatile uint32 request, reply, completed;

void core1_main(void)
{
    for (;;) {
        uint32 value = request;
        if (value != reply) {
            __dsync();
            reply = value;
        }
    }
}

int main(void)
{
    output(LED_PORT, LED_PIN);
    const uint32 interval = TIMER_HZ / 2;
    for (;;) {
        request = completed + 1;
        __dsync();
        while (reply != request) {}
        completed = reply;
        IfxPort_togglePin(LED_PORT, LED_PIN);
        delay_ticks(interval);
    }
}

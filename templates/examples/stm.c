#include "board.h"

volatile uint32 milliseconds;
static uint32 interval;

void timer_tick(void)
{
    IfxStm_increaseCompare(BOARD_STM, IfxStm_Comparator_0, interval);
    if (++milliseconds % 500 == 0) IfxPort_togglePin(LED_PORT, LED_PIN);
}

int main(void)
{
    output(LED_PORT, LED_PIN);
    IfxStm_CompareConfig config;
    IfxStm_initCompareConfig(&config);
    interval = TIMER_HZ / 1000;
    config.ticks = interval;
    config.triggerPriority = 1;
    config.typeOfService = IfxSrc_Tos_cpu0;
    if (!IfxStm_initCompare(BOARD_STM, &config)) fault();
    __enable();
    for (;;) {}
}

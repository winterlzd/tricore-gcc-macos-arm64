#include "board.h"

volatile uint32 presses;

int main(void)
{
    output(LED_PORT, LED_PIN);
    IfxPort_setPinModeInput(BUTTON_PORT, BUTTON_PIN, IfxPort_InputMode_pullUp);
    const uint32 debounce = TIMER_HZ / 50;
    boolean released = TRUE;
    for (;;) {
        boolean level = IfxPort_getPinState(BUTTON_PORT, BUTTON_PIN);
        if (level == released) continue;
        delay_ticks(debounce);
        if (IfxPort_getPinState(BUTTON_PORT, BUTTON_PIN) != level) continue;
        released = level;
        if (!released) {
            ++presses;
            IfxPort_togglePin(LED_PORT, LED_PIN);
        }
    }
}

#pragma once
#include "Port/Std/IfxPort.h"
#include "Stm/Std/IfxStm.h"

/* ${board}. Check pin routing and voltage against your board revision before use.
 * Reference wiring: active-low LED with resistor, button to GND, UART 115200 8N1. */
#define LED_PORT (&MODULE_${led_port})
#define LED_PIN ${led_pin}
#define BUTTON_PORT (&MODULE_${button_port})
#define BUTTON_PIN ${button_pin}
#define PWM_PORT LED_PORT
#define PWM_PIN LED_PIN
#define ADC_CHANNEL 0
#define UART (&MODULE_ASCLIN${index})
#define TX_PORT (&MODULE_${tx_port})
#define TX_PIN ${tx_pin}
#define RX_PORT (&MODULE_${rx_port})
#define RX_PIN ${rx_pin}
#define RX_SELECT ${select}
#define TX_ALT IfxPort_OutputIdx_alt${alt}
#define UART_BAUD 115200.0f

#if GENERATION == 4
#define BOARD_STM (&MODULE_CPU0)
#define TIMER_HZ ((uint32)IfxStm_getFrequency())
#else
#define BOARD_STM (&MODULE_STM0)
#define TIMER_HZ ((uint32)IfxStm_getFrequency(BOARD_STM))
#endif
static inline uint32 now(void) { return (uint32)IfxStm_get(BOARD_STM); }
static inline void delay_ticks(uint32 ticks)
{
    uint32 start = now();
    while ((uint32)(now() - start) < ticks) {}
}
static inline void output(Ifx_P *port, uint8 pin)
{
    IfxPort_setPinHigh(port, pin);
    IfxPort_setPinModeOutput(port, pin, IfxPort_OutputMode_pushPull, IfxPort_OutputIdx_general);
}
extern void fault(void) __attribute__((noreturn));

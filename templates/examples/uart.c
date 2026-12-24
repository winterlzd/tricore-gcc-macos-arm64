#include "board.h"
#include "Asclin/Std/IfxAsclin.h"

static void uart_init(Ifx_ASCLIN *uart)
{
#if GENERATION == 2
    const IfxAsclin_ClockSource clock = IfxAsclin_ClockSource_kernelClock;
#else
    const IfxAsclin_ClockSource clock = IfxAsclin_ClockSource_ascFastClock;
#endif
    IfxAsclin_enableModule(uart);
    while (uart->CLC.B.DISS) {}
    IfxAsclin_setClockSource(uart, IfxAsclin_ClockSource_noClock);
    uart->FRAMECON.B.MODE = IfxAsclin_FrameMode_initialise;
    uart->BITCON.B.PRESCALER = 0;
    IfxAsclin_setClockSource(uart, clock);
    if (!IfxAsclin_setBitTiming(uart, UART_BAUD, IfxAsclin_OversamplingFactor_16,
            IfxAsclin_SamplePointPosition_8, IfxAsclin_SamplesPerBit_three)) fault();
    IfxAsclin_setClockSource(uart, IfxAsclin_ClockSource_noClock);
    uart->FRAMECON.B.PEN = 0;
    uart->FRAMECON.B.STOP = IfxAsclin_StopBit_1;
    uart->DATCON.B.DATLEN = 7;
    uart->IOCR.B.ALTI = RX_SELECT;
    uart->TXFIFOCON.B.INW = 1;
    uart->RXFIFOCON.B.OUTW = 1;
    uart->FRAMECON.B.MODE = IfxAsclin_FrameMode_asc;
    IfxAsclin_setClockSource(uart, clock);
    IfxPort_setPinModeInput(RX_PORT, RX_PIN, IfxPort_InputMode_pullUp);
    IfxPort_setPinModeOutput(TX_PORT, TX_PIN, IfxPort_OutputMode_pushPull, TX_ALT);
    IfxAsclin_disableAllFlags(uart);
    uart->RXFIFOCON.B.ENI = 1;
    uart->TXFIFOCON.B.ENO = 1;
    IfxAsclin_flushRxFifo(uart);
    IfxAsclin_flushTxFifo(uart);
}

static void send_byte(uint8 value)
{
    while (UART->TXFIFOCON.B.FILL >= 16) {}
    IfxAsclin_writeTxData(UART, value);
}

/* Echo every byte. A valid Seekfree parameter packet additionally starts
 * two-channel scope telemetry (ramp and scaled ramp). Channel 1 sets gain. */
volatile float gain;
static boolean stream;

static void receive(uint8 byte)
{
    static uint8 window[8];
    for (unsigned i = 1; i < 8; ++i) window[i - 1] = window[i];
    window[7] = byte;
    if (window[0] != 0x55 || window[1] != 0x20 || window[2] != 1) return;
    uint8 sum = 0;
    float value;
    for (unsigned i = 0; i < 8; ++i) if (i != 3) sum += window[i];
    if (sum != window[3]) return;
    __builtin_memcpy(&value, window + 4, 4);
    if (value >= -100 && value <= 100) {
        gain = value;
        stream = TRUE;
    }
}

static void sample(void)
{
    static uint32 index;
    uint8 frame[12] = {0xaa, 0x12, 0, 12};
    float x = (float)(index++ % 100);
    float y = gain * x;
    __builtin_memcpy(frame + 4, &x, 4);
    __builtin_memcpy(frame + 8, &y, 4);
    uint8 sum = 0;
    for (unsigned i = 0; i < sizeof frame; ++i) sum += frame[i];
    frame[2] = sum;
    for (unsigned i = 0; i < sizeof frame; ++i) send_byte(frame[i]);
}

int main(void)
{
    uart_init(UART);
    const uint32 interval = TIMER_HZ / 50;
    uint32 last = now();
    for (const char *p = "AURIX ready\r\n"; *p; ++p) send_byte(*p);
    for (;;) {
        if (UART->RXFIFOCON.B.FILL) {
            uint8 byte = IfxAsclin_readRxData(UART);
            send_byte(byte);
            receive(byte);
        }
        if (stream && (uint32)(now() - last) >= interval) {
            last = now();
            sample();
        }
    }
}

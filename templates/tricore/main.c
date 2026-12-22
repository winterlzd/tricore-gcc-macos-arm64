#include <stdint.h>

/* CPU0 development example. Configure clocks, watchdogs and I/O for your board. */
volatile uint32_t heartbeat;

int main(void)
{
    for (;;) ++heartbeat;
}

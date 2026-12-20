#include "Cpu/Std/IfxCpu.h"
#include "Port/Std/IfxPort.h"
#include "Stm/Std/IfxStm.h"
#include "Scu/Std/IfxScuWdt.h"

extern uint32 csa_begin[], csa_end[], bss_begin[], bss_end[];
volatile uint32 delay_ticks = 5000000U; // Adjustable from GDB.

__attribute__((noinline, noreturn)) void blink(void)
{
    IfxScuWdt_disableCpuWatchdog(IfxScuWdt_getCpuWatchdogPassword());
    IfxScuWdt_disableSafetyWatchdog(IfxScuWdt_getSafetyWatchdogPassword());
    IfxPort_setPinMode(&MODULE_P33, 6, IfxPort_Mode_outputPushPullGeneral);
    for (;;) {
        IfxPort_togglePin(&MODULE_P33, 6);
        IfxStm_waitTicks(&MODULE_STM0, delay_ticks);
    }
}

// Enter by jump with CPU0 halted after reset. No calls before CSA setup.
void ram_start(void)
{
    __mtcr(CPU_PSW, 0x980U);
    __mtcr(CPU_PCXI, 0U);
    IfxCpu_initCSA(csa_begin, csa_end);
    __dsync();
    for (volatile uint32 *p = bss_begin; p < bss_end; ++p)
        *p = 0;
    blink();
}

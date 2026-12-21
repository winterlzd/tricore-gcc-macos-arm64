#include "Cpu/Std/IfxCpu.h"
#include "Scu/Std/IfxScuCcu.h"
#include "Scu/Std/IfxScuWdt.h"

extern uint32 csa0[], end0[], csa1[], end1[], isp0[], isp1[], interrupts[], traps[];
extern uint32 data_load[], data_begin[], data_end[], bss_begin[], bss_end[];
extern void start1(void), core1_main(void), fault(void) __attribute__((noreturn));
extern int main(void);

static inline __attribute__((always_inline)) void setup(uint32 *first, uint32 *end, uint32 *isp)
{
    __mtcr(CPU_PSW, 0x980U);
    __mtcr(CPU_PCXI, 0);
    IfxCpu_initCSA(first, end);
    __dsync();
    uint16 password = IfxScuWdt_getCpuWatchdogPassword();
    IfxScuWdt_clearCpuEndinit(password);
    __mtcr(CPU_BIV, (uint32)interrupts);
    __mtcr(CPU_BTV, (uint32)traps);
    __mtcr(CPU_ISP, (uint32)isp);
    IfxScuWdt_setCpuEndinit(password);
    IfxScuWdt_disableCpuWatchdog(password);
}

void boot0(void)
{
    setup(csa0, end0, isp0);
    IfxScuWdt_disableSafetyWatchdog(IfxScuWdt_getSafetyWatchdogPassword());
    const uint32 *src = data_load;
    for (volatile uint32 *p = data_begin; p < data_end; ++p) *p = *src++;
    for (volatile uint32 *p = bss_begin; p < bss_end; ++p) *p = 0;
    if (IfxScuCcu_init(&IfxScuCcu_defaultClockConfig)) fault();
    __dsync();
    if (!IfxCpu_startCore(&MODULE_CPU1, (uint32)start1)) fault();
    main();
    fault();
}

void boot1(void)
{
    setup(csa1, end1, isp1);
    core1_main();
    fault();
}

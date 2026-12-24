#include "Cpu/Std/IfxCpu.h"
#if GENERATION == 4
#include "Wtu/Std/IfxWtu.h"
#include "Clock/Std/IfxClock.h"
/* TC4Dx starts in hypervisor mode. RFH restores the context saved by CALL. */
static __attribute__((noinline)) void enter_host(void)
{
    __mtcr(CPU_VCON0, 0);
    __isync();
    __mtcr(CPU_PSW, 0xb00U);
    __isync();
    __asm__ volatile ("rfh" ::: "memory");
}
#else
#include "Scu/Std/IfxScuCcu.h"
#include "Scu/Std/IfxScuWdt.h"
#endif

extern uint32 csa0[], end0[], csa1[], end1[], isp0[], isp1[], interrupts[], traps[];
extern uint32 data_load[], data_begin[], data_end[], bss_begin[], bss_end[];
extern void start1(void), core1_main(void), fault(void) __attribute__((noreturn));
extern int main(void);

/* Development watchdog policy only. */
static inline __attribute__((always_inline)) void setup(uint32 *first, uint32 *end, uint32 *isp)
{
#if GENERATION == 4
    __mtcr(CPU_BTV, (uint32)traps);
    __mtcr(CPU_FCX, (((uint32)first >> 12) & 0xf0000U) | (((uint32)first >> 6) & 0xffffU));
    __isync();
    enter_host();
#endif
    __mtcr(CPU_PSW, 0x980U);
    __mtcr(CPU_PCXI, 0);
    __isync();
    IfxCpu_initCSA(first, end);
    __dsync();
    __isync();
#if GENERATION != 4
    uint16 password = IfxScuWdt_getCpuWatchdogPassword();
    IfxScuWdt_clearCpuEndinit(password);
#endif
    __mtcr(CPU_BIV, (uint32)interrupts);
    __mtcr(CPU_BTV, (uint32)traps);
    __mtcr(CPU_ISP, (uint32)isp);
    __isync();
#if GENERATION == 4
    IfxWtu_disableCpuWatchdog(IfxWtu_getCpuWatchdogPassword());
#else
    IfxScuWdt_setCpuEndinit(password);
    IfxScuWdt_disableCpuWatchdog(password);
#endif
}

void boot0(void)
{
    setup(csa0, end0, isp0);
#if GENERATION == 4
    IfxWtu_disableSystemWatchdog(IfxWtu_getSystemWatchdogPassword());
#else
    IfxScuWdt_disableSafetyWatchdog(IfxScuWdt_getSafetyWatchdogPassword());
#endif
    const uint32 *src = data_load;
    for (volatile uint32 *p = data_begin; p < data_end; ++p) *p = *src++;
    for (volatile uint32 *p = bss_begin; p < bss_end; ++p) *p = 0;
#if GENERATION == 4
    if (IfxClock_init(&IfxClock_defaultClockConfig)) fault();
#else
    if (IfxScuCcu_init(&IfxScuCcu_defaultClockConfig)) fault();
#endif
#ifdef EXAMPLE_multicore
    __dsync();
    if (!IfxCpu_startCore(&MODULE_CPU1, (uint32)start1)) fault();
#endif
    main();
    fault();
}

#ifdef EXAMPLE_multicore
void boot1(void)
{
    setup(csa1, end1, isp1);
    core1_main();
    fault();
}
#endif

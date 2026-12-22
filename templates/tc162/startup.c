#include <stdint.h>

extern uint32_t csa_begin[], csa_end[], data_begin[], data_end[], data_load[], bss_begin[], bss_end[];
extern int main(void);

/* No calls before the free context list is ready. Board-specific startup,
 * watchdog service, vectors and secondary cores are left to the application. */
void boot_cpu0(void)
{
    uint32_t link = 0;
    for (uint32_t *frame = csa_begin; frame < csa_end; frame += 16) {
        *frame = link;
        uintptr_t addr = (uintptr_t)frame;
        link = ((addr >> 12) & 0xf0000u) | ((addr >> 6) & 0xffffu);
        if (frame == csa_begin + 32) __asm__ volatile ("mtcr $lcx,%0" :: "d"(link));
    }
    __asm__ volatile ("dsync\nmtcr $fcx,%0\nisync" :: "d"(link) : "memory");
    const uint32_t *src = data_load;
    for (volatile uint32_t *p = data_begin; p < data_end; ++p) *p = *src++;
    for (volatile uint32_t *p = bss_begin; p < bss_end; ++p) *p = 0;
    main();
    for (;;) {}
}

#include "IfxStm_reg.h"
#include "Scu/Std/IfxScuCcu.h"
#include "zf_driver_gpio.h"

#define LED_PIN             P20_9  // 按核心板原理图修改
#define LED_INTERVAL_MS     500U   // 亮、灭各持续 500 ms

int main(void)
{
    // startup.c 已初始化时钟，按 STM 实际频率计算翻转间隔。
    const uint32 ticks = (uint32)(IfxScuCcu_getStmFrequency() / 1000.0f) * LED_INTERVAL_MS;
    gpio_init(LED_PIN, GPO, GPIO_HIGH, GPO_PUSH_PULL);

    uint32 last = MODULE_STM0.TIM0.U;
    for (;;) {
        // 无符号减法可跨越 32 位计数器回绕。
        if ((uint32)(MODULE_STM0.TIM0.U - last) >= ticks) {
            last += ticks;
            gpio_toggle_level(LED_PIN);
        }
    }
}

void core1_main(void)
{
    // CPU1 不操作 LED。
    for (;;) {}
}

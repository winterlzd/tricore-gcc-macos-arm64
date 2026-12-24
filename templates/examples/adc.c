#include "board.h"
#if GENERATION == 2
#include "Vadc/Adc/IfxVadc_Adc.h"
#elif GENERATION == 3
#include "Evadc/Adc/IfxEvadc_Adc.h"
#else
#include "Adc/Tmadc/IfxAdc_Tmadc.h"
#endif

volatile uint32 adc_raw;

int main(void)
{
#if GENERATION == 2
    IfxVadc_Adc adc;
    IfxVadc_Adc_Config config;
    IfxVadc_Adc_initModuleConfig(&config, &MODULE_VADC);
    IfxVadc_Adc_initModule(&adc, &config);
    IfxVadc_Adc_Group group;
    IfxVadc_Adc_GroupConfig g;
    IfxVadc_Adc_initGroupConfig(&g, &adc);
    g.master = g.groupId = IfxVadc_GroupId_0;
    g.arbiter.requestSlotQueueEnabled = TRUE;
    g.queueRequest.triggerConfig.gatingMode = IfxVadc_GatingMode_always;
    IfxVadc_Adc_initGroup(&group, &g);
    IfxVadc_Adc_Channel channel;
    IfxVadc_Adc_ChannelConfig ch;
    IfxVadc_Adc_initChannelConfig(&ch, &group);
    ch.channelId = ADC_CHANNEL;
    ch.resultRegister = IfxVadc_ChannelResult_0;
    IfxVadc_Adc_initChannel(&channel, &ch);
    IfxVadc_Adc_addToQueue(&channel, IFXVADC_QUEUE_REFILL);
    IfxVadc_Adc_startQueue(&group);
    for (;;) {
        Ifx_VADC_G_RES r = IfxVadc_Adc_getResult(&channel);
        if (r.B.VF) adc_raw = r.B.RESULT;
    }
#elif GENERATION == 3
    IfxEvadc_Adc adc;
    IfxEvadc_Adc_Config config;
    IfxEvadc_Adc_initModuleConfig(&config, &MODULE_EVADC);
    IfxEvadc_Adc_initModule(&adc, &config);
    IfxEvadc_Adc_Group group;
    IfxEvadc_Adc_GroupConfig g;
    IfxEvadc_Adc_initGroupConfig(&g, &adc);
    g.master = g.groupId = IfxEvadc_GroupId_0;
    g.arbiter.requestSlotQueue0Enabled = TRUE;
    g.queueRequest[0].triggerConfig.gatingMode = IfxEvadc_GatingMode_always;
    IfxEvadc_Adc_initGroup(&group, &g);
    IfxEvadc_Adc_Channel channel;
    IfxEvadc_Adc_ChannelConfig ch;
    IfxEvadc_Adc_initChannelConfig(&ch, &group);
    ch.channelId = ADC_CHANNEL;
    ch.resultRegister = IfxEvadc_ChannelResult_0;
    IfxEvadc_Adc_initChannel(&channel, &ch);
    IfxEvadc_Adc_addToQueue(&channel, IfxEvadc_RequestSource_queue0, IFXEVADC_QUEUE_REFILL);
    IfxEvadc_Adc_startQueue(&group, IfxEvadc_RequestSource_queue0);
    for (;;) {
        Ifx_EVADC_G_RES r = IfxEvadc_Adc_getResult(&channel);
        if (r.B.VF) adc_raw = r.B.RESULT;
    }
#else
    IfxAdc_enableModule(&MODULE_ADC);
    IfxAdc_Tmadc adc;
    IfxAdc_Tmadc_Config config;
    IfxAdc_Tmadc_initModuleConfig(&config, &MODULE_ADC);
    IfxAdc_Tmadc_initModule(&adc, &config);
    IfxAdc_Tmadc_Ch channel;
    IfxAdc_Tmadc_ChConfig ch;
    IfxAdc_Tmadc_initChannelConfig(&ch, &MODULE_ADC);
    ch.id = ADC_CHANNEL;
    IfxAdc_Tmadc_initChannel(&channel, &ch);
    IfxAdc_Tmadc_runModule(&adc);
    const uint32 interval = TIMER_HZ / 1000;
    for (;;) {
        IfxAdc_Tmadc_triggerChannel(&channel);
        delay_ticks(interval);
        adc_raw = IfxAdc_Tmadc_readChannelResult(&channel);
        IfxAdc_Tmadc_clearResultFlag(&channel);
    }
#endif
}

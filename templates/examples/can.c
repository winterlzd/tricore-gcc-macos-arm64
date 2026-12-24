#include "board.h"
#if GENERATION == 2
#include "Multican/Can/IfxMultican_Can.h"
#else
#include "Can/Can/IfxCan_Can.h"
#endif

/* Two nodes on the internal virtual bus, 500 kbit/s. No transceiver needed. */
volatile uint32 received;

int main(void)
{
    const uint32 interval = TIMER_HZ / 10;
#if GENERATION == 2
    IfxMultican_Can can;
    IfxMultican_Can_Config config;
    IfxMultican_Can_initModuleConfig(&config, &MODULE_CAN);
    IfxMultican_Can_initModule(&can, &config);
    IfxMultican_Can_Node node[2];
    IfxMultican_Can_MsgObj object[2];
    for (unsigned i = 0; i < 2; ++i) {
        IfxMultican_Can_NodeConfig n;
        IfxMultican_Can_Node_initConfig(&n, &can);
        n.loopBackMode = TRUE;
        n.baudrate = 500000;
        n.nodeId = i;
        IfxMultican_Can_Node_init(&node[i], &n);
        IfxMultican_Can_MsgObjConfig m;
        IfxMultican_Can_MsgObj_initConfig(&m, &node[i]);
        m.msgObjId = i;
        m.messageId = 0x123;
        m.frame = i ? IfxMultican_Frame_receive : IfxMultican_Frame_transmit;
        m.control.messageLen = IfxMultican_DataLengthCode_8;
        IfxMultican_Can_MsgObj_init(&object[i], &m);
    }
    for (;;) {
        IfxMultican_Message tx, rx;
        IfxMultican_Message_init(&tx, 0x123, received + 1, 0, IfxMultican_DataLengthCode_8);
        while (IfxMultican_Can_MsgObj_sendMessage(&object[0], &tx) == IfxMultican_Status_notSentBusy) {}
        while (!IfxMultican_Can_MsgObj_isRxPending(&object[1])) {}
        IfxMultican_Can_MsgObj_readMessage(&object[1], &rx);
        received = rx.data[0];
        delay_ticks(interval);
    }
#else
    IfxCan_Can can;
    IfxCan_Can_Config config;
    IfxCan_Can_initModuleConfig(&config, &MODULE_CAN0);
    IfxCan_Can_initModule(&can, &config);
    IfxCan_Can_Node node[2];
    for (unsigned i = 0; i < 2; ++i) {
        IfxCan_Can_NodeConfig n;
        IfxCan_Can_initNodeConfig(&n, &can);
        n.nodeId = i;
        n.busLoopbackEnabled = TRUE;
        n.frame.type = i ? IfxCan_FrameType_receive : IfxCan_FrameType_transmit;
        n.baudRate.baudrate = 500000;
        n.filterConfig.standardListSize = 1;
        n.messageRAM.standardFilterListStartAddress = 0x800 * i;
        n.messageRAM.rxBuffersStartAddress = 0x800 * i + 0x100;
        n.messageRAM.txBuffersStartAddress = 0x800 * i + 0x400;
        IfxCan_Can_initNode(&node[i], &n);
    }
    IfxCan_Filter filter = {0};
    filter.elementConfiguration = IfxCan_FilterElementConfiguration_storeInRxBuffer;
    filter.id1 = 0x123;
    filter.rxBufferOffset = IfxCan_RxBufferId_0;
    IfxCan_Can_setStandardFilter(&node[1], &filter);
    IfxCan_Message tx, rx;
    IfxCan_Can_initMessage(&tx);
    IfxCan_Can_initMessage(&rx);
    tx.messageId = 0x123;
    for (;;) {
        uint32 data[2] = {received + 1, 0};
        while (IfxCan_Can_sendMessage(&node[0], &tx, data) == IfxCan_Status_notSentBusy) {}
        while (!IfxCan_Can_isNewDataReceived(&node[1], IfxCan_RxBufferId_0)) {}
        IfxCan_Can_readMessage(&node[1], &rx, data);
        received = data[0];
        delay_ticks(interval);
    }
#endif
}

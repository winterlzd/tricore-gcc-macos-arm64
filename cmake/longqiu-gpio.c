/* Basic Longqiu GPIO API over TC26B iLLD. Use the external board pin definitions. */
#include "LQ_GPIO.h"

void PIN_Write(GPIO_Name_t pin, uint8 level)
{
    IfxPort_setPinState(PIN_GetModule(pin), PIN_GetIndex(pin),
                        level ? IfxPort_State_high : IfxPort_State_low);
}

void PIN_InitConfig(GPIO_Name_t pin, IfxPort_Mode mode, uint8 level)
{
    PIN_Write(pin, level);
    IfxPort_setPinPadDriver(PIN_GetModule(pin), PIN_GetIndex(pin),
                            IfxPort_PadDriver_cmosAutomotiveSpeed2);
    IfxPort_setPinMode(PIN_GetModule(pin), PIN_GetIndex(pin), mode);
}

uint8 PIN_Read(GPIO_Name_t pin)
{
    return IfxPort_getPinState(PIN_GetModule(pin), PIN_GetIndex(pin));
}

void PIN_Reverse(GPIO_Name_t pin)
{
    IfxPort_togglePin(PIN_GetModule(pin), PIN_GetIndex(pin));
}

void PIN_Dir(GPIO_Name_t pin, uint8 output)
{
    IfxPort_setPinMode(PIN_GetModule(pin), PIN_GetIndex(pin),
                       output ? PIN_MODE_OUTPUT : PIN_MODE_INPUT);
}

// Read descriptors only. Leave the USB interfaces available to TAS.
#include <libusb.h>
#include <stdio.h>

int main(void)
{
    libusb_context *ctx;
    libusb_device **devices;
    int err = libusb_init(&ctx);
    if (err < 0) {
        fprintf(stderr, "libusb_init: %s\n", libusb_error_name(err));
        return 1;
    }
    ssize_t count = libusb_get_device_list(ctx, &devices);
    if (count < 0) {
        fprintf(stderr, "USB enumeration: %s\n", libusb_error_name((int)count));
        libusb_exit(ctx);
        return 1;
    }
    int found = 0;
    for (ssize_t i = 0; i < count; ++i) {
        struct libusb_device_descriptor desc;
        if (libusb_get_device_descriptor(devices[i], &desc) != 0)
            continue;
        if (desc.idVendor != 0x058b && desc.idVendor != 0x0403)
            continue;
        printf("bus %u device %u %04x:%04x %s\n", libusb_get_bus_number(devices[i]),
               libusb_get_device_address(devices[i]), desc.idVendor, desc.idProduct,
               desc.idVendor == 0x0403 ? "FTDI" :
               desc.idProduct == 0x0043 ? "miniWiggler JDS" : "Infineon");
        ++found;
    }
    if (!found)
        puts("No local Infineon (058b) or FTDI (0403) USB devices detected.");
    libusb_free_device_list(devices, 1);
    libusb_exit(ctx);
    return 0;
}

#!/bin/sh
# Builds firmware/pcscope.c. Needs git and arm-none-eabi-gcc (tested with 13.2.1).
set -e
cd "$(dirname "$0")"
mkdir -p build
fetch() { # repo, commit, dir
    [ -d "$3" ] || git clone -q "https://github.com/STMicroelectronics/$1.git" "$3"
    git -C "$3" checkout -q "$2"
}
fetch cmsis_device_f1 c8e9a4a4f16b6d2cb2a2083cbe5161025280fb22 build/dev
fetch cmsis_core 1f0cb46299afcb71934d25ce1763915d407c2a5b build/core
F="-mcpu=cortex-m3 -mthumb -DSTM32F103xB -Ibuild/dev/Include -Ibuild/core/CMSIS/Core/Include -Ibuild/core/Include"
arm-none-eabi-gcc $F -c build/dev/Source/Templates/gcc/startup_stm32f103xb.s -o build/start.o
arm-none-eabi-gcc $F -Os -ffunction-sections -fdata-sections -c build/dev/Source/Templates/system_stm32f1xx.c -o build/sys.o
arm-none-eabi-gcc $F -O1 firmware/pcscope.c build/sys.o build/start.o -T firmware/link.ld \
    --specs=nano.specs --specs=nosys.specs -o build/pcscope.elf
arm-none-eabi-objcopy -O binary build/pcscope.elf build/pcscope.bin
echo "built build/pcscope.bin"

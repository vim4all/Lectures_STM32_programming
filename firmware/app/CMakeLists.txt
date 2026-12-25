# Програма з теки APP (main.c + інші .c) разом із HAL і бібліотекою course/. Викликається з run_app.sh.
cmake_minimum_required(VERSION 3.22)
project(app C ASM)
set(FW ${CMAKE_CURRENT_SOURCE_DIR}/..)
set(HAL ${FW}/Drivers/STM32G4xx_HAL_Driver)
file(GLOB APP_SRC CONFIGURE_DEPENDS ${APP}/*.c)
file(GLOB LIB_SRC ${HAL}/Src/*.c)
add_executable(app ${APP_SRC} ${FW}/course/clock.c ${FW}/course/console.c ${FW}/course/syscalls.c
    ${FW}/startup_stm32g431xx.s ${FW}/Core/Src/system_stm32g4xx.c ${LIB_SRC})
target_include_directories(app PRIVATE ${APP} ${FW}/course ${FW}/Core/Inc ${HAL}/Inc ${HAL}/Inc/Legacy
    ${FW}/Drivers/CMSIS/Device/ST/STM32G4xx/Include ${FW}/Drivers/CMSIS/Include)
target_compile_definitions(app PRIVATE STM32G431xx USE_HAL_DRIVER HAL_ADC_MODULE_ENABLED HAL_TIM_MODULE_ENABLED
    HAL_SPI_MODULE_ENABLED HAL_I2C_MODULE_ENABLED HAL_DAC_MODULE_ENABLED HAL_IWDG_MODULE_ENABLED HAL_CORDIC_MODULE_ENABLED)
set_source_files_properties(${APP_SRC} PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra")
add_custom_command(TARGET app POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:app> app.bin COMMAND ${CMAKE_SIZE} $<TARGET_FILE:app> VERBATIM)

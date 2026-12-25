/* Спільні функції навчальних прикладів. На платі NUCLEO-G431RB: LD2 = PA5, B1 = PC13, USART2 (PA2/PA3) = COM-порт ST-Link. */
#ifndef COURSE_H
#define COURSE_H

#include "stm32g4xx_hal.h"

void clock_170mhz(void);              /* HSI 16 МГц -> PLL -> 170 МГц */
void console_init(uint32_t baud);     /* USART2 для printf */
void Error_Handler(void);

extern UART_HandleTypeDef huart2;

#endif

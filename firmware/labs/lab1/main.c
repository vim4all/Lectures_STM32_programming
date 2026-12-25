/* Лабораторна робота 1, розв'язаний приклад: перемикач режимів індикації.
 * LD2 (PA5): режим 0 — погашений, 1 — блимає з частотою 1 Гц, 2 — блимає з частотою 4 Гц.
 * Світлодіоди PB0 і PB1 показують номер режиму у двійковому коді. Кнопка B1 (PC13) перемикає режими. */
#include "course.h"
#include <stdbool.h>

#define DEBOUNCE_MS 20u

static void leds_init(void)
{
    GPIO_InitTypeDef gpio = {0};

    __HAL_RCC_GPIOA_CLK_ENABLE();                 /* без тактування порт не реагує на записи */
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();

    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Pull = GPIO_NOPULL;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;
    gpio.Pin = GPIO_PIN_5;
    HAL_GPIO_Init(GPIOA, &gpio);
    gpio.Pin = GPIO_PIN_0 | GPIO_PIN_1;
    HAL_GPIO_Init(GPIOB, &gpio);

    gpio.Mode = GPIO_MODE_INPUT;                  /* підтяжка вниз уже є на платі */
    gpio.Pin = GPIO_PIN_13;
    HAL_GPIO_Init(GPIOC, &gpio);
}

/* Повертає true один раз на кожне натискання. Стан приймається, якщо не змінювався DEBOUNCE_MS. */
static bool button_pressed(uint32_t now)
{
    static bool raw, stable;
    static uint32_t changed;
    bool level = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_13) == GPIO_PIN_SET;

    if (level != raw) {
        raw = level;
        changed = now;
    }
    if (raw != stable && now - changed >= DEBOUNCE_MS) {
        stable = raw;
        return stable;
    }
    return false;
}

int main(void)
{
    static const uint32_t half_period[] = {0, 500, 125};   /* мс: 1 Гц і 4 Гц */
    uint32_t mode = 0, last = 0;

    HAL_Init();
    clock_170mhz();
    leds_init();

    while (1) {
        uint32_t now = HAL_GetTick();

        if (button_pressed(now)) {
            mode = (mode + 1) % 3;
            last = now;
            HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, mode ? GPIO_PIN_SET : GPIO_PIN_RESET);
            HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, (mode & 1u) ? GPIO_PIN_SET : GPIO_PIN_RESET);
            HAL_GPIO_WritePin(GPIOB, GPIO_PIN_1, (mode & 2u) ? GPIO_PIN_SET : GPIO_PIN_RESET);
        }
        if (mode && now - last >= half_period[mode]) {
            last += half_period[mode];
            HAL_GPIO_TogglePin(GPIOA, GPIO_PIN_5);
        }
        __WFI();                                  /* спимо до наступного переривання SysTick */
    }
}

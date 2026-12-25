/* S-метр з утриманням піка: рівень сигналу на PA0 -> стовпчик із чотирьох світлодіодів, команда get через UART.
   Розв'язаний приклад лабораторної роботи 5. */
#include "course.h"
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

/* ---------- логіка: не залежить від HAL ---------- */
#define LEVELS 4
#define HYST_MV 50                              /* гістерезис: рівень гасне на 50 мВ нижче порога */
#define HOLD_MS 300                             /* утримання піка */
static const uint16_t on_mv[LEVELS] = { 500, 1000, 1500, 2000 };

typedef struct { int level, peak; uint32_t peak_time; } Meter;

static void meter_step(Meter *m, uint32_t mv, uint32_t now)
{
    while (m->level < LEVELS && mv >= on_mv[m->level]) m->level++;
    while (m->level > 0 && mv + HYST_MV < on_mv[m->level - 1]) m->level--;
    if (m->level >= m->peak) { m->peak = m->level; m->peak_time = now; }
    else if (now - m->peak_time >= HOLD_MS) { m->peak = m->level; m->peak_time = now; }
}

static bool meter_led(const Meter *m, int i) { return i < m->level || i == m->peak - 1; }

/* ---------- драйвери ---------- */
static ADC_HandleTypeDef adc;
static const uint16_t led_pin[LEVELS] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_10 };

static void leds_init(void)
{
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_GPIOB_CLK_ENABLE();
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_10;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    HAL_GPIO_Init(GPIOB, &g);
}

static void adc_init(void)
{
    GPIO_InitTypeDef g = {0};
    ADC_ChannelConfTypeDef c = {0};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_ADC12_CLK_ENABLE();
    g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_ANALOG; HAL_GPIO_Init(GPIOA, &g);
    adc.Instance = ADC1;
    adc.Init.ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4;         /* 170 / 4 = 42,5 МГц */
    adc.Init.Resolution = ADC_RESOLUTION_12B;
    adc.Init.DataAlign = ADC_DATAALIGN_RIGHT;
    adc.Init.ScanConvMode = ADC_SCAN_DISABLE;
    adc.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
    adc.Init.NbrOfConversion = 1;
    adc.Init.ExternalTrigConv = ADC_SOFTWARE_START;
    adc.Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
    if (HAL_ADC_Init(&adc) != HAL_OK) Error_Handler();
    if (HAL_ADCEx_Calibration_Start(&adc, ADC_SINGLE_ENDED) != HAL_OK) Error_Handler();
    c.Channel = ADC_CHANNEL_1; c.Rank = ADC_REGULAR_RANK_1;
    c.SamplingTime = ADC_SAMPLETIME_247CYCLES_5;
    c.SingleDiff = ADC_SINGLE_ENDED; c.OffsetNumber = ADC_OFFSET_NONE;
    if (HAL_ADC_ConfigChannel(&adc, &c) != HAL_OK) Error_Handler();
    HAL_ADC_Start(&adc);                        /* перше перетворення */
}

static uint32_t adc_mv(void)                    /* забрати готовий результат і запустити наступне перетворення */
{
    uint32_t mv = 0;
    if (HAL_ADC_PollForConversion(&adc, 2) == HAL_OK) mv = HAL_ADC_GetValue(&adc) * 3300u / 4096u;
    HAL_ADC_Start(&adc);
    return mv;
}

/* ---------- приймання рядка через UART у перериванні ---------- */
static char line[24];
static volatile uint8_t len;
static volatile bool line_ready;                /* рядок зібрано; скидає головний цикл */
static uint8_t rx;

void USART2_IRQHandler(void) { HAL_UART_IRQHandler(&huart2); }

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *h)
{
    if (!line_ready) {
        if (rx == '\r' || rx == '\n') { if (len) { line[len] = 0; line_ready = true; } }
        else if (len < sizeof line - 1) line[len++] = (char)rx;
    }
    HAL_UART_Receive_IT(h, &rx, 1);
}

int main(void)
{
    static Meter meter;
    uint32_t last = 0;

    HAL_Init(); clock_170mhz(); console_init(115200);
    leds_init(); adc_init();
    HAL_NVIC_SetPriority(USART2_IRQn, 5, 0);
    HAL_NVIC_EnableIRQ(USART2_IRQn);
    HAL_UART_Receive_IT(&huart2, &rx, 1);

    while (1) {
        uint32_t now = HAL_GetTick();
        if (now != last) {                      /* раз на мілісекунду */
            last = now;
            meter_step(&meter, adc_mv(), now);
            for (int i = 0; i < LEVELS; i++) HAL_GPIO_WritePin(GPIOB, led_pin[i], meter_led(&meter, i) ? GPIO_PIN_SET : GPIO_PIN_RESET);
        }
        if (line_ready) {
            if (strcmp(line, "get") == 0) printf("level=%d peak=%d\r\n", meter.level, meter.peak);
            else printf("error\r\n");
            len = 0; line_ready = false;
        }
        __WFI();
    }
}

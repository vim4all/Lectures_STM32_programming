/* Лабораторна робота 4, розв'язаний приклад: вимірювач частоти аналогового сигналу з повторювачем.
 * TIM6 (20 кГц) запускає АЦП1 (PA0) і ЦАП1 (PA4); обидва потоки переносить DMA1 (канали 1 і 2, кільцеві буфери 2 x 200).
 * Кожні 100 мс у USART2 (115200): частота, розмах і стала складова. LD2 (PA5) світиться, коли сигнал є.
 * HAL використано для тактування 170 МГц і printf(), аналогову частину налаштовано через регістри. */
#include "course.h"
#include <stdbool.h>
#include <stdio.h>

#define FS    20000U                   /* частота дискретизації, Гц */
#define B     200U                     /* половина буфера: 10 мс */
#define HYST  40                       /* гістерезис детектора перетинів, коди АЦП (32 мВ) */

static volatile uint16_t in[2 * B], out[2 * B];

typedef struct { uint32_t freq_chz, vpp_mv, vdc_mv; } result_t;    /* частота - у сотих частках герца */
static volatile result_t result;
static volatile bool ready;            /* обробник -> головний цикл: новий результат */

/* ---------------------------------------------------------------- апаратна частина */
static void adc1_init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_ADC12_CLK_ENABLE();
    GPIOA->MODER |= GPIO_MODER_MODE0;                      /* PA0 - аналоговий вхід */
    ADC12_COMMON->CCR = ADC_CCR_CKMODE;                    /* 170 / 4 = 42,5 МГц */
    ADC1->CR = 0;                                          /* вийти з глибокого вимкнення */
    ADC1->CR = ADC_CR_ADVREGEN;
    HAL_Delay(1);                                          /* стабілізатору потрібно 20 мкс */
    ADC1->CR |= ADC_CR_ADCAL;
    while (ADC1->CR & ADC_CR_ADCAL) { }
    for (volatile uint32_t i = 0; i < 16; i++) { }         /* щонайменше 4 такти АЦП */
    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY)) { }
    ADC1->SMPR1 = 4U << ADC_SMPR1_SMP1_Pos;                /* 47,5 такту: 1,1 мкс */
    ADC1->SQR1 = 1U << ADC_SQR1_SQ1_Pos;                   /* одне перетворення, канал 1 */
    ADC1->CFGR |= (13U << ADC_CFGR_EXTSEL_Pos) | ADC_CFGR_EXTEN_0   /* фронт TIM6_TRGO */
                | ADC_CFGR_DMAEN | ADC_CFGR_DMACFG;        /* DMA, кільцевий режим */
}

static void dac1_init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_DAC1_CLK_ENABLE();
    GPIOA->MODER |= GPIO_MODER_MODE4;                      /* PA4 - аналоговий вихід */
    DAC1->MCR = DAC_MCR_HFSEL_1;                           /* шина швидша за 160 МГц; буфер увімкнено */
    DAC1->DHR12R1 = 2048;
    DAC1->CR = DAC_CR_TEN1 | (7U << DAC_CR_TSEL1_Pos) | DAC_CR_DMAEN1;     /* запуск від TIM6_TRGO */
    DAC1->CR |= DAC_CR_EN1;
}

static void dma_init(void)
{
    __HAL_RCC_DMA1_CLK_ENABLE();
    __HAL_RCC_DMAMUX1_CLK_ENABLE();
    DMAMUX1_Channel0->CCR = DMA_REQUEST_ADC1;              /* канал 1: АЦП -> in[] */
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)in;
    DMA1_Channel1->CNDTR = 2 * B;
    DMA1_Channel1->CCR = DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_0 | DMA_CCR_MINC | DMA_CCR_CIRC
                       | DMA_CCR_HTIE | DMA_CCR_TCIE;
    DMA1_Channel1->CCR |= DMA_CCR_EN;
    DMAMUX1_Channel1->CCR = DMA_REQUEST_DAC1_CHANNEL1;     /* канал 2: out[] -> ЦАП */
    DMA1_Channel2->CPAR = (uint32_t)&DAC1->DHR12R1;
    DMA1_Channel2->CMAR = (uint32_t)out;
    DMA1_Channel2->CNDTR = 2 * B;
    DMA1_Channel2->CCR = DMA_CCR_DIR | DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_1 | DMA_CCR_MINC | DMA_CCR_CIRC;
    DMA1_Channel2->CCR |= DMA_CCR_EN;
    HAL_NVIC_SetPriority(DMA1_Channel1_IRQn, 1, 0);
    HAL_NVIC_EnableIRQ(DMA1_Channel1_IRQn);
}

static void tim6_start(uint32_t fs)
{
    __HAL_RCC_TIM6_CLK_ENABLE();
    TIM6->ARR = SystemCoreClock / fs - 1U;                 /* 170 МГц / 20 кГц = 8500 */
    TIM6->CR2 = TIM_CR2_MMS_1;                             /* TRGO = подія оновлення */
    ADC1->CR |= ADC_CR_ADSTART;                            /* АЦП чекає на запуск */
    TIM6->CR1 = TIM_CR1_CEN;
}

/* ---------------------------------------------------------------- оброблення одного блока */
static void process(const volatile uint16_t *x, volatile uint16_t *y)
{
    static uint32_t sum, n, first, last, cross, blocks;
    static uint16_t lo = 0xFFFF, hi;
    static int32_t level = 2048;                           /* стала складова попереднього інтервалу */
    static bool above;

    for (uint32_t i = 0; i < B; i++, n++) {
        uint16_t v = x[i];
        y[i] = v;                                          /* повторювач: сюди можна вставити фільтр */
        sum += v;
        if (v < lo) lo = v;
        if (v > hi) hi = v;
        if (above && v < level - HYST) above = false;
        if (!above && v > level + HYST) {                  /* перетин знизу вгору */
            above = true;
            if (cross++ == 0) first = n;
            last = n;
        }
    }
    if (++blocks < 10U) return;                            /* 10 блоків = 100 мс */
    level = (int32_t)(sum / n);
    result.vdc_mv = level * 3300U / 4096U;
    result.vpp_mv = (hi - lo) * 3300U / 4096U;
    /* (cross - 1) періодів між першим і останнім перетином */
    result.freq_chz = cross > 1U ? (uint32_t)((uint64_t)(cross - 1U) * FS * 100U / (last - first)) : 0U;
    ready = true;
    sum = n = cross = blocks = 0;
    lo = 0xFFFF;
    hi = 0;
}

void DMA1_Channel1_IRQHandler(void)
{
    uint32_t isr = DMA1->ISR;

    DMA1->IFCR = DMA_IFCR_CGIF1;
    if (isr & DMA_ISR_HTIF1) process(&in[0], &out[0]);
    if (isr & DMA_ISR_TCIF1) process(&in[B], &out[B]);
}

int main(void)
{
    HAL_Init();
    clock_170mhz();
    console_init(115200);
    GPIO_InitTypeDef led = { .Pin = GPIO_PIN_5, .Mode = GPIO_MODE_OUTPUT_PP };
    __HAL_RCC_GPIOA_CLK_ENABLE();
    HAL_GPIO_Init(GPIOA, &led);
    for (uint32_t i = 0; i < 2 * B; i++) out[i] = 2048;

    adc1_init();
    dac1_init();
    dma_init();
    tim6_start(FS);

    while (1) {
        __WFI();
        if (!ready) continue;
        ready = false;
        result_t r = { result.freq_chz, result.vpp_mv, result.vdc_mv };
        HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, r.freq_chz ? GPIO_PIN_SET : GPIO_PIN_RESET);
        printf("f=%lu.%02lu Hz Upp=%lu mV U0=%lu mV\r\n", r.freq_chz / 100U, r.freq_chz % 100U, r.vpp_mv, r.vdc_mv);
    }
}

/* Лабораторна робота 2, розв'язаний приклад: регулятор яскравості LD2 з плавним переходом.
 * TIM2_CH1 (PA5) — ШІМ 1 кГц; TIM6 — переривання кожні 5 мс, крок яскравості 1 %;
 * B1 (PC13) — переривання EXTI13, брязкіт усуває одноразовий TIM7, рівень 0 -> 25 -> 50 -> 75 -> 100 -> 0 %. */
#include "stm32g4xx.h"
#include <stdbool.h>

#define CORE_HZ     16000000u          /* після скидання МК працює від HSI16 */
#define PWM_HZ      1000u
#define PWM_STEPS   100u               /* 1 крок = 1 % */
#define DEBOUNCE_MS 20u

static volatile uint32_t target;       /* бажана яскравість, %: пише TIM7, читає TIM6 */

/* Будь-який фронт на кнопці (перезапуск відліку під час брязкоту) лише запускає TIM7 на 20 мс. */
void EXTI15_10_IRQHandler(void)
{
    if (EXTI->PR1 & EXTI_PR1_PIF13) {
        EXTI->PR1 = EXTI_PR1_PIF13;    /* прапорець скидають записом одиниці */
        TIM7->CNT = 0;
        TIM7->CR1 |= TIM_CR1_CEN;
    }
}

/* Кнопка не змінювала стану 20 мс: тепер її рівню можна вірити. */
void TIM7_IRQHandler(void)
{
    static bool pressed;
    bool level = (GPIOC->IDR & GPIO_IDR_ID13) != 0;

    TIM7->SR = ~TIM_SR_UIF;
    if (level && !pressed)
        target = target >= 100 ? 0 : target + 25;
    pressed = level;
}

void TIM6_DAC_IRQHandler(void)
{
    TIM6->SR = ~TIM_SR_UIF;
    if (TIM2->CCR1 < target)
        TIM2->CCR1++;
    else if (TIM2->CCR1 > target)
        TIM2->CCR1--;
}

static void pwm_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM2EN;
    (void)RCC->APB1ENR1;               /* затримка після ввімкнення тактування */

    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~GPIO_AFRL_AFSEL5) | (1u << GPIO_AFRL_AFSEL5_Pos);   /* AF1 = TIM2_CH1 */
    GPIOA->MODER = (GPIOA->MODER & ~GPIO_MODER_MODE5) | GPIO_MODER_MODE5_1;

    TIM2->PSC = CORE_HZ / (PWM_HZ * PWM_STEPS) - 1;
    TIM2->ARR = PWM_STEPS - 1;
    TIM2->CCR1 = 0;
    TIM2->CCMR1 = TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1M_1 | TIM_CCMR1_OC1PE;                  /* ШІМ, режим 1 */
    TIM2->CCER = TIM_CCER_CC1E;
    TIM2->CR1 = TIM_CR1_ARPE;
    TIM2->EGR = TIM_EGR_UG;            /* перенести PSC, ARR і CCR1 у робочі регістри */
    TIM2->CR1 |= TIM_CR1_CEN;
}

/* Одноразовий таймер на 20 мс: після переповнення сам зупиняється (OPM). */
static void debounce_timer_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM7EN;
    (void)RCC->APB1ENR1;
    TIM7->PSC = CORE_HZ / 10000 - 1;
    TIM7->ARR = DEBOUNCE_MS * 10 - 1;
    TIM7->CR1 = TIM_CR1_OPM;
    TIM7->EGR = TIM_EGR_UG;
    TIM7->SR = 0;
    TIM7->DIER = TIM_DIER_UIE;
    NVIC_SetPriority(TIM7_IRQn, 2);    /* той самий пріоритет, що в EXTI: обробники не переривають один одного */
    NVIC_EnableIRQ(TIM7_IRQn);
}

static void step_timer_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM6EN;
    (void)RCC->APB1ENR1;
    TIM6->PSC = CORE_HZ / 10000 - 1;   /* 10 кГц */
    TIM6->ARR = 50 - 1;                /* 5 мс */
    TIM6->EGR = TIM_EGR_UG;
    TIM6->SR = 0;                      /* UG встановив прапорець: скидаємо до дозволу переривання */
    TIM6->DIER = TIM_DIER_UIE;
    NVIC_SetPriority(TIM6_DAC_IRQn, 3);
    NVIC_EnableIRQ(TIM6_DAC_IRQn);
    TIM6->CR1 = TIM_CR1_CEN;
}

static void button_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOCEN;
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;
    GPIOC->MODER &= ~GPIO_MODER_MODE13;                                       /* вхід */
    SYSCFG->EXTICR[3] = (SYSCFG->EXTICR[3] & ~SYSCFG_EXTICR4_EXTI13) | SYSCFG_EXTICR4_EXTI13_PC;
    EXTI->RTSR1 |= EXTI_RTSR1_RT13;                                           /* обидва фронти: брязкіт є і під час відпускання */
    EXTI->FTSR1 |= EXTI_FTSR1_FT13;
    EXTI->IMR1 |= EXTI_IMR1_IM13;
    NVIC_SetPriority(EXTI15_10_IRQn, 2);
    NVIC_EnableIRQ(EXTI15_10_IRQn);
}

int main(void)
{
    pwm_init();
    step_timer_init();
    debounce_timer_init();
    button_init();

    while (1)
        __WFI();                       /* усю роботу виконують таймери й переривання */
}

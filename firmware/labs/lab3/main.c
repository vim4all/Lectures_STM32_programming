/* Лабораторна робота 3, розв'язаний приклад: регулятор яскравості LD2 з керуванням через UART.
 * Продовжує приклад роботи 2: ШІМ на TIM2_CH1 (PA5), плавна зміна в TIM6, кнопка B1 з усуненням брязкоту на TIM7.
 * USART2 (PA2, PA3), 115200 8N1. Команди: Set Level 0..100 | Set Fade 1..50 | Get all.
 * Відповідь на кожну команду — рядок OK, дані або ERROR <причина>. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

/* ==================== 1. Розбір команд: не залежить від мікроконтролера ==================== */

#define LINE_MAX_LEN 40                /* найдовша команда разом із завершальним нулем */
#define MAX_WORDS    5

/* Дії приладу. На платі це таймери, у тесті на комп'ютері — звичайні змінні. */
void     dev_set_level(uint32_t percent);
uint32_t dev_level(void);
void     dev_set_fade(uint32_t ms);
uint32_t dev_fade(void);

/* Ділить рядок на слова, замінюючи пробіли нулями. Повертає кількість слів (не більше ніж max + 1). */
static int split(char *s, char *word[], int max)
{
    int n = 0;
    while (*s) {
        while (*s == ' ') *s++ = '\0';
        if (!*s) break;
        if (n == max) return max + 1;  /* зайві слова: виклик побачить, що їх забагато */
        word[n++] = s;
        while (*s && *s != ' ') s++;
    }
    return n;
}

/* Ціле без знака з перевіркою: лише цифри, значення в межах lo..hi. */
static bool parse_uint(const char *s, uint32_t lo, uint32_t hi, uint32_t *out)
{
    uint32_t v = 0;
    if (!*s) return false;
    for (; *s; s++) {
        if (*s < '0' || *s > '9') return false;
        v = v * 10 + (uint32_t)(*s - '0');
        if (v > hi) return false;      /* зупиняємося раніше, ніж можливе переповнення */
    }
    *out = v;
    return v >= lo;
}

/* Виконує одну команду (рядок буде змінено) і записує відповідь без символів кінця рядка. */
void execute(char *line, char *reply, size_t size)
{
    char *w[MAX_WORDS];
    int n = split(line, w, MAX_WORDS);
    uint32_t x;

    if (n == 3 && !strcmp(w[0], "Set") && !strcmp(w[1], "Level")) {
        if (parse_uint(w[2], 0, 100, &x)) { dev_set_level(x); snprintf(reply, size, "OK"); }
        else snprintf(reply, size, "ERROR level must be 0..100");
    } else if (n == 3 && !strcmp(w[0], "Set") && !strcmp(w[1], "Fade")) {
        if (parse_uint(w[2], 1, 50, &x)) { dev_set_fade(x); snprintf(reply, size, "OK"); }
        else snprintf(reply, size, "ERROR fade must be 1..50");
    } else if (n == 2 && !strcmp(w[0], "Get") && !strcmp(w[1], "all")) {
        snprintf(reply, size, "Level = %u, Fade = %u", (unsigned)dev_level(), (unsigned)dev_fade());
    } else {
        snprintf(reply, size, "ERROR unknown command");
    }
}

#ifndef UNIT_TEST
/* ==================== 2. Апаратна частина ==================== */
#include "stm32g4xx.h"

#define CORE_HZ     16000000u          /* після скидання МК працює від HSI16 */
#define BAUD        115200u
#define PWM_HZ      1000u
#define PWM_STEPS   100u               /* 1 крок = 1 % */
#define DEBOUNCE_MS 20u

static volatile uint32_t target;       /* бажана яскравість, % */
static volatile uint32_t fade_ms = 5;  /* тривалість зміни на 1 %, мс */
static volatile bool button_event;     /* TIM7 повідомляє головному циклу про натискання */

void     dev_set_level(uint32_t percent) { target = percent; }
uint32_t dev_level(void)                 { return target; }
void     dev_set_fade(uint32_t ms)       { fade_ms = ms; }
uint32_t dev_fade(void)                  { return fade_ms; }

/* ---------- кільцевий буфер приймача: пише лише обробник, читає лише головний цикл ---------- */
#define RX_SIZE 128u                   /* степінь двійки */
static volatile uint8_t rx_buf[RX_SIZE];
static volatile uint32_t rx_head, rx_tail;

void USART2_IRQHandler(void)
{
    if (USART2->ISR & USART_ISR_ORE)
        USART2->ICR = USART_ICR_ORECF; /* інакше переривання повторюватиметься без кінця */
    if (USART2->ISR & USART_ISR_RXNE) {
        uint8_t c = (uint8_t)USART2->RDR;                  /* читання RDR скидає RXNE */
        if (rx_head - rx_tail < RX_SIZE) {
            rx_buf[rx_head % RX_SIZE] = c;
            rx_head++;
        }
    }
}

static bool uart_getc(char *c)
{
    if (rx_head == rx_tail) return false;
    *c = (char)rx_buf[rx_tail % RX_SIZE];
    rx_tail++;
    return true;
}

static void uart_puts(const char *s)
{
    while (*s) {
        while (!(USART2->ISR & USART_ISR_TXE)) { }
        USART2->TDR = (uint8_t)*s++;
    }
}

static void uart_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_USART2EN;
    (void)RCC->APB1ENR1;               /* затримка після ввімкнення тактування */
    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~(GPIO_AFRL_AFSEL2 | GPIO_AFRL_AFSEL3))
                  | (7u << GPIO_AFRL_AFSEL2_Pos) | (7u << GPIO_AFRL_AFSEL3_Pos);           /* AF7 = USART2 */
    GPIOA->PUPDR = (GPIOA->PUPDR & ~GPIO_PUPDR_PUPD3) | GPIO_PUPDR_PUPD3_0;                /* RX не «висить» без кабелю */
    GPIOA->MODER = (GPIOA->MODER & ~(GPIO_MODER_MODE2 | GPIO_MODER_MODE3))
                 | GPIO_MODER_MODE2_1 | GPIO_MODER_MODE3_1;
    USART2->BRR = (CORE_HZ + BAUD / 2) / BAUD;                                             /* 139 */
    USART2->CR1 = USART_CR1_UE | USART_CR1_TE | USART_CR1_RE | USART_CR1_RXNEIE;
    NVIC_SetPriority(USART2_IRQn, 1);  /* приймач терміновіший за кнопку і плавний перехід */
    NVIC_EnableIRQ(USART2_IRQn);
}

/* ---------- кнопка, як у роботі 2 ---------- */
void EXTI15_10_IRQHandler(void)
{
    if (EXTI->PR1 & EXTI_PR1_PIF13) {
        EXTI->PR1 = EXTI_PR1_PIF13;
        TIM7->CNT = 0;                 /* кожен фронт перезапускає відлік 20 мс */
        TIM7->CR1 |= TIM_CR1_CEN;
    }
}

void TIM7_IRQHandler(void)
{
    static bool pressed;
    bool level = (GPIOC->IDR & GPIO_IDR_ID13) != 0;

    TIM7->SR = ~TIM_SR_UIF;
    if (level && !pressed) {
        target = target >= 100 ? 0 : (target / 25 + 1) * 25;     /* наступний із рівнів 25, 50, 75, 100 */
        button_event = true;
    }
    pressed = level;
}

/* ---------- плавний перехід: переривання кожну мілісекунду ---------- */
void TIM6_DAC_IRQHandler(void)
{
    static uint32_t ms;
    TIM6->SR = ~TIM_SR_UIF;
    if (++ms < fade_ms) return;
    ms = 0;
    if (TIM2->CCR1 < target)
        TIM2->CCR1++;
    else if (TIM2->CCR1 > target)
        TIM2->CCR1--;
}

static void timers_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM2EN | RCC_APB1ENR1_TIM6EN | RCC_APB1ENR1_TIM7EN;
    (void)RCC->APB1ENR1;

    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~GPIO_AFRL_AFSEL5) | (1u << GPIO_AFRL_AFSEL5_Pos);   /* AF1 = TIM2_CH1 */
    GPIOA->MODER = (GPIOA->MODER & ~GPIO_MODER_MODE5) | GPIO_MODER_MODE5_1;
    TIM2->PSC = CORE_HZ / (PWM_HZ * PWM_STEPS) - 1;
    TIM2->ARR = PWM_STEPS - 1;
    TIM2->CCR1 = 0;
    TIM2->CCMR1 = TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1M_1 | TIM_CCMR1_OC1PE;                  /* ШІМ, режим 1 */
    TIM2->CCER = TIM_CCER_CC1E;
    TIM2->CR1 = TIM_CR1_ARPE;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->CR1 |= TIM_CR1_CEN;

    TIM6->PSC = 16 - 1;                /* 1 МГц */
    TIM6->ARR = 1000 - 1;              /* 1 мс */
    TIM6->EGR = TIM_EGR_UG;
    TIM6->SR = 0;
    TIM6->DIER = TIM_DIER_UIE;
    NVIC_SetPriority(TIM6_DAC_IRQn, 3);
    NVIC_EnableIRQ(TIM6_DAC_IRQn);
    TIM6->CR1 = TIM_CR1_CEN;

    TIM7->PSC = CORE_HZ / 10000 - 1;
    TIM7->ARR = DEBOUNCE_MS * 10 - 1;
    TIM7->CR1 = TIM_CR1_OPM;           /* одноразовий */
    TIM7->EGR = TIM_EGR_UG;
    TIM7->SR = 0;
    TIM7->DIER = TIM_DIER_UIE;
    NVIC_SetPriority(TIM7_IRQn, 2);
    NVIC_EnableIRQ(TIM7_IRQn);
}

static void button_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOCEN;
    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;
    GPIOC->MODER &= ~GPIO_MODER_MODE13;
    SYSCFG->EXTICR[3] = (SYSCFG->EXTICR[3] & ~SYSCFG_EXTICR4_EXTI13) | SYSCFG_EXTICR4_EXTI13_PC;
    EXTI->RTSR1 |= EXTI_RTSR1_RT13;
    EXTI->FTSR1 |= EXTI_FTSR1_FT13;
    EXTI->IMR1 |= EXTI_IMR1_IM13;
    NVIC_SetPriority(EXTI15_10_IRQn, 2);
    NVIC_EnableIRQ(EXTI15_10_IRQn);
}

int main(void)
{
    static char line[LINE_MAX_LEN], reply[64];
    size_t len = 0;
    bool too_long = false;
    char c;

    timers_init();
    button_init();
    uart_init();

    while (1) {
        while (uart_getc(&c)) {
            if (c != '\r' && c != '\n') {                  /* збираємо рядок */
                if (len < LINE_MAX_LEN - 1) line[len++] = c;
                else too_long = true;                      /* зайве відкидаємо, але пам'ятаємо про це */
                continue;
            }
            if (len == 0) continue;                        /* порожній рядок або друга половина \r\n */
            line[len] = '\0';
            if (too_long) snprintf(reply, sizeof reply, "ERROR line too long");
            else execute(line, reply, sizeof reply);
            uart_puts(reply);
            uart_puts("\r\n");
            len = 0;
            too_long = false;
        }
        if (button_event) {                                /* повідомлення з ініціативи приладу */
            button_event = false;
            snprintf(reply, sizeof reply, "Level = %u\r\n", (unsigned)target);
            uart_puts(reply);
        }
        __disable_irq();                                   /* між перевіркою і WFI байт не загубиться: */
        if (rx_head == rx_tail && !button_event) __WFI();  /* WFI прокидається й від відкладеного переривання */
        __enable_irq();
    }
}
#endif

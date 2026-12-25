from nbgen import *
SRC = open(os.path.join(REPO, 'firmware/labs/lab2/main.c'), encoding='utf-8').read()
nb = Lab('2')
nb.header(['Ознайомитися з контролером переривань NVIC і лініями зовнішніх переривань EXTI',
           'Навчитися розраховувати переддільник і період таймера',
           'Дослідити режими таймерів: відлік часу, ШІМ, захоплення',
           'Написати програму, у якій усю роботу виконують таймери й переривання',
           'Виміряти частоту, коефіцієнт заповнення й завантаження ядра та порівняти їх із розрахунком'])
nb.toc([(0, 'Короткі теоретичні відомості', 'theory'), (0, 'Обладнання та схема', 'hardware'), (0, 'Хід роботи', 'work'),
        (1, '1. Розрахунок таймера', 'calc'), (1, '2. Таймер викликає переривання', 'irq'),
        (1, '3. Розв\'язаний приклад: регулятор яскравості', 'example'), (1, '4. 🔬 Дослідження ШІМ', 'pwm'), (1, '5. Вимірювання частоти захопленням', 'capture'), (1, '6. Запуск на платі', 'board'),
        (0, 'Індивідуальні завдання', 'variants'), (0, 'Ваша програма та автоматична перевірка', 'my'),
        (0, 'Зміст звіту', 'report'), (0, 'Контрольні питання', 'control'), (0, 'Висновки', 'conclusions')])
nb.md('''
**Як виконувати роботу.** Прочитайте теорію, виконайте всі комірки (*Run → Run All Cells*) і розберіть приклад. Потім напишіть програму свого варіанта, доведіть автоматичну перевірку до зелених позначок і запустіть той самий код на платі. **Збережіть програму: у [лабораторній роботі 3](Лб3_UART.ipynb) ви додасте до неї керування з комп'ютера.** Теорія докладно — у лекціях [8](Лекція_08_Переривання.ipynb) і [9](Лекція_09_Таймери.ipynb).
''')
nb.md(r'''
---
## Короткі теоретичні відомості <a class="anchor" id="theory"></a>

**Переривання** зупиняє основну програму, виконує функцію-обробник і повертає керування туди, де програму перервали. Щоб воно спрацювало, його дозволяють у трьох місцях: у самій периферії (наприклад, біт `UIE` регістра `TIMx->DIER`), у контролері NVIC (`NVIC_EnableIRQ`) і в ядрі (дозволено після скидання). Обробник **мусить скинути прапорець** у периферії, інакше його буде викликано знову одразу після завершення. Менше число пріоритету означає вищу терміновість.

**Таймер** лічить імпульси частоти $f_{TIM}$, поділеної переддільником. Частота оновлення (переповнення)

$$f_{UEV} = \frac{f_{TIM}}{(PSC + 1)(ARR + 1)}. \qquad (1)$$

**ШІМ** (широтно-імпульсна модуляція, PWM). У режимі 1 вихід активний, поки $CNT < CCR$, тому коефіцієнт заповнення

$$D = \frac{CCR}{ARR + 1}, \qquad (2)$$

а найменший крок його зміни дорівнює $1/(ARR+1)$.

**Захоплення** (input capture) записує значення лічильника в `CCR` у момент фронту на вході. Якщо між двома фронтами лічильник збільшився на $N$, то

$$f = \frac{f_{TIM}}{(PSC + 1)\,N}. \qquad (3)$$

**Шпаруватість і коефіцієнт заповнення.** У завданнях відсотки означають коефіцієнт заповнення $D = t_{імп}/T$. Шпаруватість у строгому значенні — обернена величина $T/t_{імп}$.

**Сервопривід** керується імпульсами, що повторюються кожні 20 мс (50 Гц). Кут задає тривалість імпульсу. У цій роботі приймаємо 0,5 мс для 0° і 2,5 мс для 180°:

$$t_{імп} = 0{,}5 + 2\,\frac{\alpha}{180°}\ \text{мс}. \qquad (4)$$

Межі залежать від моделі сервоприводу, тому на реальному пристрої їх уточнюють; багато приводів розраховано на 1…2 мс.

**Датчик HC-SR04** після імпульсу на вході TRIG (не менше 10 мкс) випромінює ультразвук і видає на виході ECHO імпульс, тривалість якого дорівнює часу поширення звуку до перешкоди й назад:

$$l = \frac{v\,t}{2} \approx \frac{t}{58}\ \text{см}, \quad t\ \text{— у мікросекундах.} \qquad (5)$$
''')
nb.setup(r'''
# ---------- засоби перевірки лабораторної роботи ----------
def level_at(mcu, pin, t):
    return next((v for q, v in reversed(mcu.trace(pin)) if q <= t), 0)

def steady(mcu, pin, t0, t1, v):
    return level_at(mcu, pin, t0) == v and not any(t0 < t < t1 for t, _ in mcu.trace(pin))

def pulses(mcu, pin, t0=0.0, t1=1e9):
    """[(початок, тривалість), …] додатних імпульсів на відрізку часу."""
    out, start = [], None
    for t, v in mcu.trace(pin):
        if v: start = t
        elif start is not None:
            if t0 <= start and t <= t1: out.append((start, t - start))
            start = None
    return out

def duty_at(mcu, pin, t, span=0.02):
    """Коефіцієнт заповнення на відрізку [t, t + span]; працює і для сталого рівня 0 або 1."""
    s, v, q = 0.0, level_at(mcu, pin, t), t
    for x, lv in mcu.trace(pin):
        if t < x < t + span: s += v*(x - q); q, v = x, lv
    return (s + v*(t + span - q))/span

def report(items, mcu=None):
    """Друкує результати вимог [(текст, виконано), …]; повертає True, якщо виконано все."""
    extra = [(f'емулятор попереджає: {w}', False) for _, w in mcu.warnings] + [(f'аварія програми: {w}', False) for _, w in mcu.log] if mcu else []
    for s, ok in items + extra: print(('✅ ' if ok else '❌ ') + s)
    good = all(ok for _, ok in items + extra)
    print('\nУсі вимоги виконано.' if good else '\nЄ невиконані вимоги: порівняйте осцилограму із завданням.')
    return good
''')
nb.md('''
---
## Обладнання та схема <a class="anchor" id="hardware"></a>

Плата NUCLEO-G431RB, макетна плата, з'єднувальні дроти й деталі свого варіанта: 2 сервоприводи (наприклад, SG90), RGB-світлодіод зі спільним катодом, кнопки, 4 світлодіоди з резисторами 330 Ом, датчик HC-SR04, для варіантів 3 і 4 — осцилограф або генератор.

| Призначення | Вивід МК | Функція |
|---|---|---|
| Кнопка B1 (на платі) | PC13 | EXTI13, натиснута = 1 |
| Додаткові кнопки (варіанти 3, 6) | PB4, PB5 | до землі, підтяжка вгору в МК, натиснута = 0 |
| Сервопривід 1 / R / прямий вихід генератора | PA6 | TIM3_CH1, AF2 |
| Сервопривід 2 / G / інверсний вихід генератора | PA7 | TIM3_CH2, AF2 |
| B світлодіода RGB | PB0 | TIM3_CH3, AF2 |
| Вхід частотоміра / ECHO датчика HC-SR04 | PA0 | TIM2_CH1, AF1 |
| TRIG датчика HC-SR04 | PB5 | вихід |
| Чотири світлодіоди (варіанти 4, 7) | PB0, PB1, PB2, PB10 | 1 — світить |

> ⚠️ Після скидання на PB4 і PB6 увімкнено стягувальні резистори USB Type-C (близько 5 кОм), сильніші за внутрішню підтяжку, тому кнопка на PB4 завжди читалася б як натиснута. Вимкніть їх: `RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN; (void)RCC->APB1ENR1; PWR->CR3 |= PWR_CR3_UCPD_DBDIS;`. У програмах із HAL це вже робить `HAL_MspInit()` з `firmware/course/clock.c`. Емулятор цих резисторів не моделює.
>
> ⚠️ Сервопривід живіть від окремих 5 В, а не від виводу МК; землі джерела й плати з'єднайте. Вихід ECHO датчика HC-SR04 має рівень 5 В: під'єднайте його через подільник напруги.
''')
nb.code(r'''
with schemdraw.Drawing(fontsize=12, unit=2.2) as d:
    ic = d.add(elm.Ic(pins=[elm.IcPin(name='PB5', side='right', slot='4/4'), elm.IcPin(name='PA0', side='right', slot='2/4'),
                            elm.IcPin(name='PA6', side='left', slot='4/4'), elm.IcPin(name='GND', side='left', slot='2/4')],
                      edgepadW=1.3, edgepadH=.5, pinspacing=1.3, leadlen=.6).label('STM32G431RB', 'top'))
    x0 = ic.PB5[0]; ye = ic.PA0[1]; yt = ic.PB5[1]
    # датчик HC-SR04 з подільником на ECHO
    hc = d.add(elm.Ic(pins=[elm.IcPin(name='TRIG', side='left', slot='4/4'), elm.IcPin(name='ECHO', side='left', slot='2/4'), elm.IcPin(name='5 В', side='top', slot='1/1'), elm.IcPin(name='GND', side='bottom', slot='1/1')],
                      edgepadW=1.3, edgepadH=.5, pinspacing=1.3, leadlen=.6).theta(0).at((x0 + 5.6, yt)).anchor('TRIG').label('HC-SR04', 'right'))
    d.add(elm.Line().endpoints(ic.PB5, hc.TRIG))
    d.add(elm.Line().endpoints(ic.PA0, (x0 + 1.4, ye))); d.add(elm.Dot().at((x0 + 1.4, ye)))
    d.add(elm.Resistor().endpoints((x0 + 1.4, ye), (x0 + 4.4, ye)).label('R1 1 кОм')); d.add(elm.Line().endpoints((x0 + 4.4, ye), hc.ECHO))
    d.add(elm.Resistor().endpoints((x0 + 1.4, ye), (x0 + 1.4, ye - 2.4)).label('R2 2 кОм', 'bottom')); d.add(elm.Ground().at((x0 + 1.4, ye - 2.4)))
    d.add(elm.Ground().at(hc.GND)); d.add(elm.Vdd().at(hc.absanchors['5 В']).label('5 В'))
    # сервопривід
    xs = ic.PA6[0]
    sv = d.add(elm.Ic(pins=[elm.IcPin(name='PWM', side='right', slot='4/4'), elm.IcPin(name='GND', side='right', slot='2/4'), elm.IcPin(name='5 В', side='top', slot='1/1')],
                      edgepadW=1.2, edgepadH=.5, pinspacing=1.3, leadlen=.6).theta(0).at((xs - 1.6, ic.PA6[1])).anchor('PWM').label('Серво-\nпривід', 'left'))
    d.add(elm.Line().endpoints(sv.PWM, ic.PA6)); d.add(elm.Line().endpoints(sv.GND, ic.GND)); d.add(elm.Vdd().at(sv.absanchors['5 В']).label('5 В'))
    xm = (sv.GND[0] + ic.GND[0])/2; d.add(elm.Dot().at((xm, ic.GND[1]))); d.add(elm.Ground().at((xm, ic.GND[1])))
''')
nb.md(r'''
**Рис. 1.** Під'єднання сервоприводу та датчика HC-SR04. Подільник R1, R2 зменшує 5 В до $5\cdot2/(1 + 2) \approx 3{,}3$ В.

---
## Хід роботи <a class="anchor" id="work"></a>

### 1. Розрахунок таймера <a class="anchor" id="calc"></a>

**Приклад.** Потрібне переривання 100 разів на секунду, $f_{TIM} = 16$ МГц. За формулою (1) добуток $(PSC+1)(ARR+1)$ дорівнює $16\cdot10^6/100 = 160\,000$. Це більше за 65 536, тому одного 16-бітного регістра не вистачить: обираємо $PSC + 1 = 16$ (лічильник працює на 1 МГц), тоді $ARR + 1 = 10\,000$.

Функція нижче перебирає всі пари, що дають потрібну частоту найточніше, і вибирає найбільший ARR: так ШІМ матиме найдрібніший крок.
''')
nb.code(r'''
def timer(f_out, f_tim=16e6, bits=16):
    """Повертає (PSC, ARR, фактична частота): найменша похибка, а за однакової — найбільший ARR."""
    top, best = 2**bits, None
    n = f_tim/f_out
    p0 = max(int(np.ceil(n/top)), 1)
    for p in range(p0, min(p0 + 400, 65536) + 1):
        a = int(round(n/p))
        if not 2 <= a <= top: continue
        f = f_tim/(p*a); key = (round(abs(f/f_out - 1), 9), p)
        if best is None or key < best[0]: best = (key, p - 1, a - 1, f)
    return best[1:]

print(f'{"Частота, Гц":>12}{"PSC":>8}{"ARR":>8}{"Фактично, Гц":>15}{"Похибка":>12}{"Крок ШІМ":>12}')
for f in (1, 50, 100, 1000, 7000, 440, 38000):
    p, a, fr = timer(f)
    print(f'{f:>12}{p:>8}{a:>8}{fr:>15.4f}{(fr/f - 1)*100:>11.4f}%{100/(a + 1):>11.4f}%'.replace('.', ','))
''', hidden=False)
nb.md('''
### 2. Таймер викликає переривання <a class="anchor" id="irq"></a>

Програма перемикає PA5 в обробнику таймера TIM6. Обчисліть очікувану частоту самостійно, перш ніж дивитися на результат.
''')
nb.c('tick', r'''
#include "stm32g4xx.h"

volatile uint32_t ticks;

void TIM6_DAC_IRQHandler(void)
{
    TIM6->SR = ~TIM_SR_UIF;                  /* без цього рядка обробник викликатиметься безперервно */
    ticks++;
    GPIOA->ODR ^= GPIO_ODR_OD5;
}

int main(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM6EN;
    (void)RCC->APB1ENR1;                     /* затримка після ввімкнення тактування */
    GPIOA->MODER = (GPIOA->MODER & ~GPIO_MODER_MODE5) | GPIO_MODER_MODE5_0;

    TIM6->PSC = 16 - 1;                      /* 16 МГц / 16 = 1 МГц */
    TIM6->ARR = 10000 - 1;                   /* 1 МГц / 10000 = 100 Гц */
    TIM6->EGR = TIM_EGR_UG;                  /* завантажити PSC негайно */
    TIM6->SR = 0;
    TIM6->DIER = TIM_DIER_UIE;
    NVIC_EnableIRQ(TIM6_DAC_IRQn);
    TIM6->CR1 = TIM_CR1_CEN;

    while (1)
        __WFI();
}
''')
nb.code('''
mcu = Board(fw['tick']).run(ms=205)
scope(mcu, ['PA5'], t1=0.1, irq=True, title='Перемикання PA5 в обробнику TIM6'); plt.show()
f_irq = 16e6/(16*10000)
print(f"Викликів обробника за 0,2 с: {mcu.var('ticks')} (розрахунок {f_irq*0.2:.0f})")
print(f"Частота на PA5: {mcu.freq('PA5'):.3f} Гц (розрахунок {f_irq/2:.1f} Гц: за період потрібно два перемикання)")
print(f'Завантаження ядра: {mcu.cpu_load():.4%}')
''', hidden=False)
nb.md('''
**Дослідіть самостійно.** Закоментуйте рядок `TIM6->SR = ~TIM_SR_UIF;` і виконайте комірки ще раз. Зверніть увагу на кількість викликів і завантаження ядра, а потім поясніть результат. Поверніть рядок на місце.

### 3. Розв'язаний приклад: регулятор яскравості <a class="anchor" id="example"></a>

**Завдання прикладу.** Кожне натискання B1 змінює яскравість LD2: 0 → 25 → 50 → 75 → 100 → 0 %. Перехід плавний: 1 % кожні 5 мс.

| Вузол | Режим | Розрахунок |
|---|---|---|
| TIM2_CH1 (PA5) | ШІМ 1 кГц, 100 рівнів | PSC + 1 = 16 МГц / (1 кГц · 100) = 160, ARR + 1 = 100 |
| TIM6 | переривання кожні 5 мс | PSC + 1 = 1600 (10 кГц), ARR + 1 = 50 |
| EXTI13 | обидва фронти B1 | запускає відлік TIM7 |
| TIM7 | одноразовий, 20 мс | PSC + 1 = 1600, ARR + 1 = 200, біт OPM |

Чому кнопка проходить через таймер? Контакти брязкають і під час натискання, і **під час відпускання**. Якби обробник EXTI просто відраховував паузу після першого фронту, брязкіт відпускання сприймався б як нове натискання. Тому кожен фронт лише перезапускає TIM7, а рівень кнопки читаємо, коли вона не змінювалася 20 мс. Текст програми збігається з файлом `firmware/labs/lab2/main.c`.
''')
nb.c('example', SRC)
nb.code('''
mcu = Board(fw['example'])
for t in (0.1, 0.4, 0.7, 1.0): mcu.press(t, 0.1, bounce=4)
mcu.run(s=1.4)
t = np.arange(0, 1.38, 0.005); D = [duty_at(mcu, 'PA5', x, 0.005)*100 for x in t]
plt.figure(figsize=(10, 3.4)); plt.plot(t, D, color='#4f46e5')
for x in (0.1, 0.4, 0.7, 1.0): plt.axvline(x, color='#dc2626', ls='--', lw=1)
plt.text(0.105, 92, 'натискання B1', color='#dc2626'); plt.xlabel('Час, с'); plt.ylabel('Яскравість, %'); plt.title('Плавна зміна яскравості LD2'); plt.show()
scope(mcu, ['PA5'], t0=0.65, t1=0.655, title='ШІМ після другого натискання (50 %)'); plt.show()

got = [duty_at(mcu, 'PA5', x) for x in (0.35, 0.65, 0.95, 1.3)]
report([(f"частота ШІМ {mcu.freq('PA5', 0.65):.1f} Гц (розрахунок 1000)", abs(mcu.freq('PA5', 0.65) - 1000) < 1),
        ('рівні 25, 50, 75, 100 %: ' + ', '.join(f'{x:.1%}' for x in got), np.allclose(got, [.25, .5, .75, 1], atol=.005)),
        ('перехід на 25 % триває 125 мс', abs(np.argmax(np.array(D) >= 24.9)*0.005 - 0.1 - 0.02 - 0.125 - 0.005) < 0.02)], mcu)
print(f'Завантаження ядра: {mcu.cpu_load():.3%}')
''', hidden=False)
nb.md('''
### 4. 🔬 Дослідження ШІМ <a class="anchor" id="pwm"></a>

Змінюйте PSC, ARR і CCR та порівнюйте розрахунок за формулами (1), (2) з вимірюванням в емуляторі. Знайдіть значення для сервоприводу: 50 Гц, імпульс 1,5 мс.
''')
nb.c('pwm', r'''
#include "stm32g4xx.h"

volatile uint32_t psc = 15, arr = 999, ccr = 250;       /* значення підставляє зошит перед запуском */

int main(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM3EN;
    (void)RCC->APB1ENR1;
    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~GPIO_AFRL_AFSEL6) | (2u << GPIO_AFRL_AFSEL6_Pos);    /* AF2 = TIM3_CH1 */
    GPIOA->MODER = (GPIOA->MODER & ~GPIO_MODER_MODE6) | GPIO_MODER_MODE6_1;
    TIM3->PSC = psc;
    TIM3->ARR = arr;
    TIM3->CCR1 = ccr;
    TIM3->CCMR1 = TIM_CCMR1_OC1M_2 | TIM_CCMR1_OC1M_1 | TIM_CCMR1_OC1PE;
    TIM3->CCER = TIM_CCER_CC1E;
    TIM3->EGR = TIM_EGR_UG;
    TIM3->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    while (1)
        __WFI();
}
''')
nb.code('''
def run_pwm(PSC=15, ARR=999, CCR=250):
    T = (PSC + 1)*(ARR + 1)/16e6; mcu = Board(fw['pwm'])
    for name, v in (('psc', PSC), ('arr', ARR), ('ccr', CCR)):     # змінні ще не ініціалізовані: правимо їхню копію у Flash
        a = fw['pwm'].symbols[name][0] - fw['pwm'].symbols['_sdata'][0] + fw['pwm'].symbols['_sidata'][0]
        mcu.uc.mem_write(a, int(v).to_bytes(4, 'little'))
    mcu.run(s=4*T + 1e-3)
    scope(mcu, ['PA6'], t0=1e-4, t1=1e-4 + 3*T, title='TIM3_CH1 (PA6)'); plt.show()
    f, D = 1/T, min(CCR/(ARR + 1), 1)
    print(f'Розрахунок: f = {f:.2f} Гц, D = {D:.2%}, імпульс {D*T*1e6:.1f} мкс')
    print(f"Емулятор:   f = {mcu.freq('PA6', 1e-4 + T):.2f} Гц, D = {duty_at(mcu, 'PA6', 1e-4 + T, 2*T):.2%}")

interact(run_pwm, PSC=widgets.IntSlider(value=15, min=0, max=319, continuous_update=False), ARR=widgets.IntSlider(value=999, min=9, max=20000, step=10, continuous_update=False),
         CCR=widgets.IntSlider(value=250, min=0, max=20000, step=10, continuous_update=False));
''', hidden=False)
nb.md('''
### 5. Вимірювання частоти захопленням <a class="anchor" id="capture"></a>

Програма вимірює період сигналу на PA0 за допомогою TIM2. Лічильник TIM2 має 32 розряди, тому на 1 МГц він переповнюється лише раз на 71 хвилину, а різниця двох беззнакових значень правильна навіть тоді.
''')
nb.c('capture', r'''
#include "stm32g4xx.h"

volatile uint32_t period;                    /* мкс */

void TIM2_IRQHandler(void)
{
    static uint32_t last;
    uint32_t now = TIM2->CCR1;               /* читання CCR1 скидає прапорець CC1IF */

    period = now - last;
    last = now;
}

int main(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM2EN;
    (void)RCC->APB1ENR1;
    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~GPIO_AFRL_AFSEL0) | (1u << GPIO_AFRL_AFSEL0_Pos);    /* AF1 = TIM2_CH1 */
    GPIOA->MODER = (GPIOA->MODER & ~GPIO_MODER_MODE0) | GPIO_MODER_MODE0_1;
    TIM2->PSC = 16 - 1;                      /* 1 МГц: одиниця лічби — 1 мкс */
    TIM2->ARR = 0xFFFFFFFF;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->CCMR1 = TIM_CCMR1_CC1S_0;          /* канал 1 — вхід TI1 */
    TIM2->CCER = TIM_CCER_CC1E;              /* захоплення за переднім фронтом */
    TIM2->DIER = TIM_DIER_CC1IE;
    NVIC_EnableIRQ(TIM2_IRQn);
    TIM2->CR1 = TIM_CR1_CEN;
    while (1)
        __WFI();
}
''')
nb.code('''
print(f'{"Подано, Гц":>12}{"Період, мкс":>13}{"Виміряно, Гц":>15}{"Похибка":>10}{"Межа похибки":>15}{"Ядро":>9}')
for f in (100, 440, 1000, 3000, 7000, 10000):
    mcu = Board(fw['capture']).square('PA0', f, 0.3); mcu.run(s=max(6/f, 2e-3)); N = mcu.var('period')
    print(f'{f:>12}{N:>13}{1e6/N:>15.2f}{(1e6/N/f - 1)*100:>9.2f}%{100*f/1e6:>14.2f}%{mcu.cpu_load():>9.2%}'.replace('.', ','))
''', hidden=False)
nb.md('''
Похибка зростає з частотою, бо період містить менше одиниць лічби: ±1 мкс від 100 мкс — це вже 1 %. Щоб зменшити її, збільшують частоту лічильника або вимірюють тривалість кількох періодів.

### 6. Запуск на платі <a class="anchor" id="board"></a>

```bash
cd firmware
./run_app.sh labs/lab2 flash
```

Частоту й коефіцієнт заповнення перевірте осцилографом або логічним аналізатором.

---
## Індивідуальні завдання <a class="anchor" id="variants"></a>

**У всіх варіантах обов'язково використайте апаратні таймери та переривання.** Рухи й ефекти не повинні залежати від брязкоту контактів. Виводи — з таблиці розділу «Обладнання та схема».

| Варіант | Завдання |
|:---:|---|
| 1 | **Два сервоприводи.** Після ввімкнення перший (PA6) стоїть у положенні 0°, другий (PA7) — 180°. Поки натиснуто B1, перший повільно (від 20 до 90 градусів за секунду) рухається в бік збільшення кута, другий — зменшення; рух припиняється, коли кнопку відпущено або досягнуто крайнього положення. Кожне наступне натискання рухає обидва приводи в напрямку, протилежному попередньому. |
| 2 | **Перетікання кольору.** RGB-світлодіод (R — PA6, B — PB0) плавно переходить від червоного до синього й назад. Перехід в один бік триває 10 с і має не менше ніж 30 градацій. Натискання B1 зупиняє ефект на поточному кольорі, повторне — продовжує його з того самого місця. |
| 3 | **Генератор імпульсів.** Частота від 100 до 10 000 Гц, коефіцієнт заповнення від 1 до 99 %. B1 перемикає частоту, кнопка PB4 — коефіцієнт заповнення; після останнього значення настає перше. Кожна величина має не менше ніж 20 значень, рівномірно розподілених по діапазону. Сигнал: PA6 — прямий, PA7 — інверсний. |
| 4 | **Частотомір.** Вхід PA0: імпульси 100 Гц…10 кГц з коефіцієнтом заповнення 10…90 %. Світлодіоди PB0, PB1, PB2, PB10: немає сигналу — жоден не світить; до 1 кГц — один; 1…3 кГц — два; 3…7 кГц — три; вище 7 кГц — чотири. |
| 5 | **Сервоприводи з поверненням.** Після ввімкнення обидва приводи стоять у положенні 90°. Поки натиснуто B1, перший (PA6) рухається в бік збільшення кута, другий (PA7) — зменшення (20…90 градусів за секунду), до відпускання кнопки або крайнього положення. Наступне натискання повертає обидва в початкове положення, далі все повторюється. |
| 6 | **Змішувач кольорів.** RGB-світлодіод (PA6, PA7, PB0) і три кнопки: B1 — R, PB4 — G, PB5 — B. Спочатку світлодіод погашений. Кожне натискання збільшує яскравість свого кольору на 10 %; після 100 % натискання зменшують її на 10 %, після 0 % — знову збільшують. |
| 7 | **Вимірювач відстані.** Датчик HC-SR04 (TRIG — PB5, ECHO — PA0), світлодіоди PB0, PB1, PB2, PB10. Відстань понад 1 м — жоден не світить, 75…100 см — один, 50…75 см — два, 25…50 см — три, менше 25 см — чотири. Натискання B1 інвертує індикацію (менше 25 см — жоден, понад 1 м — усі), повторне повертає початкову. Вимірювання — не рідше ніж 5 разів на секунду. |

---
## Ваша програма та автоматична перевірка <a class="anchor" id="my"></a>

Установіть номер варіанта, напишіть програму замість заготовки й виконайте обидві комірки. Якщо працюєте з HAL, замініть заголовок комірки на `%%stm32 my hal` і під'єднайте `course.h`. Перевірка триває до хвилини: вона імітує кнопки, генератор або датчик. Залиште в головному циклі сон `__WFI()`, як у прикладі: без нього емулятор виконує кожен такт порожнього циклу, і перевірка триває кілька хвилин.
''')
nb.code('VARIANT = 1        # <-- номер вашого варіанта (1..7)', hidden=False)
nb.c('my', r'''
#include "stm32g4xx.h"

int main(void)
{
    /* 1. Увімкніть тактування портів і таймерів.
     * 2. Налаштуйте виводи, таймери, EXTI та NVIC.
     * 3. Обробники переривань напишіть вище. */

    while (1)
        __WFI();
}
''')
CHECK = r'''
L4 = ['PB0', 'PB1', 'PB2', 'PB10']
angle = lambda m, p, t: next(((w*1e3 - .5)*90 for s, w in reversed(pulses(m, p, t - .06, t)) ), None)      # кут за формулою (4)

def servo_ok(m, pins, t1):
    """50 Гц і тривалість імпульсу 0,5…2,5 мс протягом усього часу."""
    P = [pulses(m, p, .03, t1) for p in pins]
    return all(len(x) > 10 and np.allclose(np.diff([s for s, _ in x]), .02, atol=2e-3 + 1e-4) and all(.48e-3 < w < 2.52e-3 for _, w in x) for x in P)

def angles(m, times): return [[angle(m, p, t) if angle(m, p, t) is not None else -999 for t in times] for p in ('PA6', 'PA7')]

def check_1(new):
    m = new(); m.press(.5, 1.0, bounce=3); m.press(2.0, .5, bounce=3); m.press(3.0, 10, bounce=3); m.run(s=13.5)
    a, b = angles(m, [.45, .9, 1.4, 1.75, 1.95, 2.45, 2.9, 12.9]); v = (a[2] - a[1])/.5; v1 = (angle(m, 'PA6', .9) - angle(m, 'PA6', .7))/.2      # дві ділянки: рух має бути рівномірним
    return m, ['PA6', 'PA7'], (.4, 3.2), [('імпульси 50 Гц тривалістю 0,5…2,5 мс', servo_ok(m, ('PA6', 'PA7'), 13)), (f'початкове положення 0° і 180° (виміряно {a[0]:.0f}° і {b[0]:.0f}°)', abs(a[0]) < 3 and abs(b[0] - 180) < 3),
        (f'поки кнопку натиснуто, кути змінюються назустріч ({v:.0f} °/с)', 18 <= v <= 95 and abs(v1 - v) < 13 and abs((b[1] - b[2])/.5 - v) < .15*v + 2), ('після відпускання рух припиняється', abs(a[4] - a[3]) < 1.5 and abs(b[4] - b[3]) < 1.5 and a[3] > 15),
        ('друге натискання рухає у зворотний бік', a[5] < a[4] - 5 and b[5] > b[4] + 5), ('третє натискання знову збільшує кут 1; рух зупиняється на 180° і 0°', abs(a[7] - 180) < 3 and abs(b[7]) < 3)]

def check_2(new):
    m = new(); m.press(14, .1, bounce=3); m.press(16, .1, bounce=3); m.run(s=23); T = np.arange(.1, 22.9, .1); r = np.array([duty_at(m, 'PA6', t) for t in T]); b = np.array([duty_at(m, 'PB0', t) for t in T])
    at = lambda x, t: x[int(round((t - .1)/.1))]; up = (T > .3) & (T < 9.8); lv = {round(x, 2) for x in r[up]}; w = [x for _, x in pulses(m, 'PA6', 1, 9)]
    return m, ['PA6', 'PB0'], (5, 5.05), [('початковий колір червоний, через 10 с — синій, ще через 10 с руху — знову червоний', at(r, .1) > .9 and at(b, .1) < .1 and at(r, 10) < .1 and at(b, 10) > .9 and at(r, 22) > .9 and at(b, 22) < .1),
        ('червоний плавно спадає, синій зростає', all(np.diff(r[up]) < .02) and all(np.diff(b[up]) > -.02) and abs(at(r, 5) - .5) < .1), (f'не менше 30 градацій (виявлено {len(lv)})', len(lv) >= 30),
        ('ШІМ не блимає помітно для ока (понад 100 Гц)', m.freq('PA6', 5) > 100 if len(m.edges('PA6', t0=5)) else False), ('перше натискання зупиняє ефект', np.ptp([at(r, x) for x in np.arange(14.3, 15.9, .2)]) < .02 and .2 < at(r, 15) < .8),
        ('друге продовжує з того самого місця', abs(at(r, 16.4) - at(r, 15.8)) < .12 and at(r, 19) - at(r, 15.8) > .15)]

def check_3(new):
    def sweep(pin, active, n=45):
        m = new(); out = []; m.run(ms=60)
        for k in range(n):
            t = m.t; out.append((m.freq('PA6', t - .045), duty_at(m, 'PA6', t - .045, .04))); m.press(t + 1e-3, .045, pin=pin, bounce=2, active=active); m.run(ms=140)
        return m, np.array(out)
    m = new(); m.drive('PB4', 1); m1, F = sweep('PC13', 1); m2, D = sweep('PB4', 0); f, d = F[:, 0], D[:, 1]
    def even(x, lo, hi, tol):
        u = np.sort(x); u = u[np.concatenate([[True], np.diff(u) > tol])]                 # однакові значення з похибкою вимірювання рахуємо один раз
        return len(u) >= 20 and abs(u[0] - lo) < tol*3 and abs(u[-1] - hi) < tol*3 and np.ptp(np.diff(u)) < .25*np.mean(np.diff(u)) + tol, len(u)
    ef, nf = even(f, 100, 10000, 25); ed, nd = even(d, .01, .99, .004); inv = [duty_at(m2, 'PA6', .1 + .19*k, .02) + duty_at(m2, 'PA7', .1 + .19*k, .02) for k in range(5)]
    return m1, ['PA6', 'PA7'], (.02, .05), [(f'B1 змінює частоту від 100 до 10 000 Гц рівномірно ({nf} значень, {f.min():.0f}…{f.max():.0f} Гц)', ef), (f'PB4 змінює коефіцієнт заповнення від 1 до 99 % рівномірно ({nd} значень, {d.min():.0%}…{d.max():.0%})', ed),
        ('частота не залежить від кнопки PB4', np.ptp(D[:, 0]) < .01*D[0, 0]), ('сигнал на PA7 інверсний', np.allclose(inv, 1, atol=.01) and level_at(m1, 'PA6', .05) != level_at(m1, 'PA7', .05))]

def check_4(new):
    n = lambda m: sum(m.level(p) for p in L4); res = []; m0 = new(); m0.drive('PA0', 0); m0.run(s=.5); res.append(('без сигналу жоден світлодіод не світить', n(m0) == 0))
    for f, D, want in ((120, .5, 1), (900, .1, 1), (1200, .5, 2), (2800, .9, 2), (3300, .5, 3), (6600, .1, 3), (7500, .5, 4), (9900, .9, 4)):
        m = new(); m.square('PA0', f, D); m.run(s=.35 if f < 500 else .25); res.append((f'{f} Гц, заповнення {D:.0%}: світлодіодів {n(m)} (потрібно {want})', n(m) == want and all(m.level(p) for p in L4[:want])))
    m = new(); m.square('PA0', 5000, .5, t_end=.2); m.run(s=.2); a = n(m); m.run(s=1.3); res.append(('після зникнення сигналу світлодіоди гаснуть', a == 3 and n(m) == 0))
    return m, ['PA0'] + L4, (.19, 1.4), res

def check_5(new):
    m = new(); m.press(.5, 1.0, bounce=3); m.press(2.0, .2, bounce=3); m.press(7, 6, bounce=3); m.run(s=13.5); a, b = angles(m, [.45, .9, 1.4, 1.75, 1.95, 6.8, 12.9]); v = (a[2] - a[1])/.5; v1 = (angle(m, 'PA6', .9) - angle(m, 'PA6', .7))/.2      # дві ділянки: рух має бути рівномірним
    return m, ['PA6', 'PA7'], (.4, 3.2), [('імпульси 50 Гц тривалістю 0,5…2,5 мс', servo_ok(m, ('PA6', 'PA7'), 13)), (f'початкове положення 90° (виміряно {a[0]:.0f}° і {b[0]:.0f}°)', abs(a[0] - 90) < 3 and abs(b[0] - 90) < 3),
        (f'поки кнопку натиснуто, кути змінюються назустріч ({v:.0f} °/с)', 18 <= v <= 95 and abs(v1 - v) < 13 and abs((b[1] - b[2])/.5 - v) < .15*v + 2), ('після відпускання рух припиняється', abs(a[4] - a[3]) < 1.5 and a[3] > 105),
        ('друге натискання повертає обидва приводи до 90°', abs(a[5] - 90) < 3 and abs(b[5] - 90) < 3), ('третє рухає знову до крайніх положень', abs(a[6] - 180) < 3 and abs(b[6]) < 3)]

def check_6(new):
    m = new(); m.drive('PB4', 1); m.drive('PB5', 1); m.run(ms=100); P = ('PA6', 'PA7', 'PB0'); val = lambda: [round(duty_at(m, p, m.t - .03, .02)*100) for p in P]; v0 = val(); seq = {}
    for pin, act, k in (('PC13', 1, 0), ('PB4', 0, 1), ('PB5', 0, 2)):
        seq[k] = []; base = val()
        for _ in range(23 if k == 0 else 12): m.press(m.t + 1e-3, .06, pin=pin, bounce=3, active=act); m.run(ms=150); seq[k].append(val())
        others = [x[j] == base[j] for x in seq[k] for j in range(3) if j != k]; seq[k] = ([x[k] for x in seq[k]], all(others))
    up = [10*(j + 1) for j in range(10)] + [90, 80]; full = [10*(j + 1) for j in range(10)] + [90 - 10*j for j in range(10)] + [10, 20, 30]; near = lambda a, b: all(abs(x - y) <= 1 for x, y in zip(a, b))
    return m, list(P), (.05, .1), [('після ввімкнення світлодіод погашений', v0 == [0, 0, 0]), ('B1: 10…100 %, назад до 0 % і знову вгору', near(seq[0][0], full)), ('PB4 так само керує зеленим', near(seq[1][0], up)), ('PB5 так само керує синім', near(seq[2][0], up)),
        ('кожна кнопка змінює лише свій колір', all(s[1] for s in seq.values()))]

def check_7(new):
    n = lambda m: sum(m.level(p) for p in L4)
    def sonar(m, dist):                                       # модель датчика: луна через 0,45 мс після імпульсу TRIG
        m.drive('PA0', 0); orig = m.pin_update; st = {'t': None, 'bad': 0, 'n': 0}
        def upd(pin):
            v0 = m.traces['PB5'][-1][1] if m.traces.get('PB5') else 0; orig(pin)
            if pin == 'PB5' and m.traces['PB5'][-1][1] != v0:
                if not v0: st['t'] = m.t
                elif st['t'] is not None:
                    st['bad'] += m.t - st['t'] < 9.9e-6; st['n'] += 1; w = 58e-6*dist(m.t); m.drive('PA0', 1, m.t + .45e-3); m.drive('PA0', 0, m.t + .45e-3 + w)
        m.pin_update = upd; return st
    res = []
    for d, want in ((150, 0), (110, 0), (90, 1), (78, 1), (60, 2), (40, 3), (28, 3), (20, 4), (5, 4)):
        m = new(); st = sonar(m, lambda t: d); m.run(s=.7); a = n(m); ok = a == want and all(m.level(p) for p in L4[:want])
        if d in (150, 60, 5): m.press(m.t + 1e-3, .08, bounce=3); m.run(s=.6); b = n(m); m.press(m.t + 1e-3, .08, bounce=3); m.run(s=.6); ok = ok and b == 4 - want and n(m) == want; s = f'; після натискання {b} (потрібно {4 - want}), після другого {n(m)}'
        else: s = ''
        res.append((f'{d} см: світлодіодів {a} (потрібно {want}){s}', ok))
    res.append((f'імпульс TRIG не коротший за 10 мкс, вимірювань за секунду: {st["n"]/m.t:.0f}', st['bad'] == 0 and st['n']/m.t >= 5))
    return m, ['PB5', 'PA0'] + L4, (0, .5), res

def check(variant=None, name='my'):
    if name == 'my' and 'TIM' not in src['my']:
        print('⏳ Програму ще не виконано: у комірці %%stm32 my лише заготовка.'); return
    v = variant or VARIANT; m, pins, (t0, t1), items = globals()[f'check_{v}'](lambda: Board(fw[name]))
    scope(m, (['PC13'] if v != 4 else []) + pins, t0=t0, t1=min(t1, m.t), names={'PC13': 'B1'}, title=f'Варіант {v}: ваша програма'); plt.show()
    used = {e[2] for e in m.exceptions} - {'SysTick', 'Reset'}
    items.append(('працюють апаратний таймер і переривання: ' + (', '.join(sorted(used)) or 'не виявлено'), bool(used) and any(m.p[f'TIM{k}'].on for k in (1, 2, 3, 4, 6, 7, 8, 15, 16, 17))))
    return report(items, m)
'''
nb.code(CHECK.strip('\n') + "\n\nresult = check()")
nb.md('''
---
## Зміст звіту <a class="anchor" id="report"></a>

1. Тема, мета, завдання варіанта.
2. Схема під'єднання.
3. Розрахунок PSC, ARR і CCR для кожного використаного таймера за формулами (1)–(5).
4. Перелік переривань програми, їхні пріоритети та призначення.
5. Текст програми з коментарями.
6. Осцилограми з емулятора та результат автоматичної перевірки; порівняння виміряних величин із розрахунком.
7. Результат роботи на платі.
8. Висновки. Якщо ви користувалися засобами штучного інтелекту, зазначте, для чого саме і як перевірили результат.
''')
nb.md(nb.section('Контрольні питання', 'control') + '''

1. У яких трьох місцях треба дозволити переривання від таймера?
2. Що станеться, якщо обробник не скине прапорець переривання?
3. Розрахуйте PSC і ARR для переривання з частотою 25 Гц, якщо таймер тактується частотою 170 МГц.
4. Скільки градацій яскравості можливо за частоти ШІМ 20 кГц і тактової частоти таймера 170 МГц?
5. Навіщо потрібне попереднє завантаження (preload) регістрів ARR і CCR?
6. Чому змінну, спільну для обробника й головного циклу, оголошують `volatile`? Чи достатньо цього для операції `counter++`?
7. Чим захоплення таймером краще за вимірювання часу в обробнику EXTI?
8. Чому одного очікування 20 мс після першого фронту недостатньо, щоб усунути брязкіт?
9. Як зміниться тривалість імпульсу для сервоприводу з кутом 45°, якщо діапазон становить 1…2 мс?
10. Що таке пріоритет витіснення і навіщо в прикладі EXTI15_10 та TIM7 мають однаковий пріоритет?
''')
nb.conclusions()
nb.footer()
if __name__ == '__main__': print(nb.save())

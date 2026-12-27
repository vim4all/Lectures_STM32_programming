from nbgen import *

# допоміжна функція, однакова в усіх прикладах цієї лекції
AF = r'''
/* Вивід pin порту p: альтернативна функція af (тактування порту вже ввімкнено) */
static void pin_af(GPIO_TypeDef *p, uint32_t pin, uint32_t af)
{
    p->AFR[pin / 8U] = (p->AFR[pin / 8U] & ~(0xFU << (4U * (pin % 8U)))) | (af << (4U * (pin % 8U)));
    p->MODER = (p->MODER & ~(3U << (2U * pin))) | (2U << (2U * pin));
}
'''

nb = NB('09')
nb.header(['Будова таймера: лічильник, попередній дільник, регістр періоду, подія оновлення',
           'Вибір PSC і ARR для заданої частоти, попереднє завантаження регістрів',
           'Широтно-імпульсна модуляція: вирівнювання за краєм і за центром, роздільність і частота',
           'ШІМ як простий ЦАП, керування сервоприводом і триколірним світлодіодом',
           'Комплементарні виходи та мертвий час таймера TIM1',
           'Захоплення входу, вимірювання періоду, тривалості й частоти, похибки методів',
           'Режим енкодера, запуск АЦП і ЦАП, двопозиційна частотна модуляція'])
nb.toc([(0, 'Як влаштований таймер', 'basics'),
        (1, '🔬 Калькулятор PSC і ARR', 'calc-psc'),
        (1, '⚙️ Переривання за оновленням', 'demo-update'),
        (1, '⚙️ Навіщо попереднє завантаження', 'demo-preload'),
        (0, 'Широтно-імпульсна модуляція', 'pwm'),
        (1, '⚙️ Вирівнювання за краєм і за центром', 'demo-pwm'),
        (1, '🔬 Частота чи роздільність', 'model-pwm'),
        (0, 'Застосування ШІМ', 'apply'),
        (1, '⚙️ ШІМ і RC-фільтр замість ЦАП', 'demo-dac'),
        (1, '⚙️ Сервопривід', 'demo-servo'),
        (0, 'Комплементарні виходи та мертвий час', 'deadtime'),
        (0, 'Захоплення входу та вимірювання частоти', 'capture'),
        (1, '⚙️ Період і тривалість імпульсу', 'demo-pwmin'),
        (1, '⚙️ Два частотоміри', 'demo-freq'),
        (1, '🔬 Який метод точніший', 'model-freq'),
        (0, 'Енкодер, запуск інших модулів, частотна модуляція', 'more'),
        (1, '⚙️ Квадратурний енкодер', 'demo-enc'),
        (1, '⚙️ Двопозиційна частотна модуляція', 'demo-fsk'),
        (0, 'Задачі', 'tasks'),
        (0, '📌 Підсумок лекції', 'summary'),
        (0, '📚 Рекомендована література', 'references')])
nb.setup(r'''
# ---------- допоміжні функції цієї лекції ----------
BLUE, RED, GREEN, ORANGE, VIOLET, GRAY = '#2563eb', '#dc2626', '#16a34a', '#f59e0b', '#7c3aed', '#64748b'

def compare(rows):
    """Таблиця «формула / емулятор / відхилення»; rows: (назва, формула, вимір, одиниця)."""
    print(f"{'Величина':<40}{'формула':>12}{'емулятор':>12}   {'од.':<6}{'відхилення':>10}")
    for name, a, b, unit in rows:
        print(f'{name:<40}{a:>12.5g}{b:>12.5g}   {unit:<6}{(b/a - 1)*100:>+9.2f} %')

def box(ax, x, y, w, h, text, color=BLUE, fs=10):
    """Прямокутник структурної схеми; (x, y) — лівий нижній кут."""
    ax.add_patch(patches.FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.08', fc=color, ec=color, alpha=0.13))
    ax.add_patch(patches.FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=0.08', fc='none', ec=color, lw=1.5))
    ax.text(x + w/2, y + h/2, text, ha='center', va='center', fontsize=fs)

def arrow(ax, *pts, color='#334155', text='', dy=0.12, fs=9):
    """Ламана зі стрілкою в кінці через задані точки."""
    for p, q in zip(pts[:-2], pts[1:-1]): ax.plot(*zip(p, q), color=color, lw=1.4, solid_capstyle='round')
    ax.annotate('', pts[-1], pts[-2], arrowprops=dict(arrowstyle='-|>', color=color, lw=1.4, shrinkA=0, shrinkB=0))
    if text: ax.text((pts[0][0] + pts[1][0])/2, pts[0][1] + dy, text, ha='center', fontsize=fs, color=color)

def canvas(w, h, size):
    fig, ax = plt.subplots(figsize=size); ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis('off'); ax.grid(False)
    return fig, ax
''')

# ================================================================= 1
nb.md(r'''
---

# Як влаштований таймер <a class="anchor" id="basics"></a>

''' + nb.goals(['Обчислювати PSC і ARR для заданої частоти й оцінювати похибку',
                'Налаштовувати ШІМ і обирати компроміс між частотою та роздільністю',
                'Розраховувати RC-фільтр для ШІМ-ЦАП і мертвий час півмоста',
                'Вимірювати період, тривалість імпульсу й частоту сигналу',
                'Обирати метод вимірювання частоти за очікуваною похибкою',
                'Користуватися режимом енкодера та запуском інших модулів від таймера']) + nb.concepts([
    ('CNT', 'Лічильник: змінюється на 1 за кожен такт після попереднього дільника'),
    ('PSC (prescaler)', 'Попередній дільник: ділить частоту таймера на PSC + 1'),
    ('ARR (auto-reload register)', 'Значення, після якого лічильник починає спочатку; період — ARR + 1 тактів'),
    ('CCRx (capture/compare register)', 'Регістр каналу: поріг порівняння або захоплене значення лічильника'),
    ('Подія оновлення (update event)', 'Момент переповнення: набувають чинності нові PSC, ARR, CCR, виникає запит переривання'),
    ('Попереднє завантаження (preload)', 'Нове значення чекає в буфері до події оновлення')]))
nb.md(r'''
Паузу можна відміряти й порожнім циклом, але тоді ядро зайняте, а точність залежить від компілятора та переривань. **Таймер** — апаратний лічильник, який працює сам: рахує такти, порівнює лічильник із заданими числами й перемикає виводи без участі програми. Тому ШІМ, що формується таймером, не «тремтить», навіть коли ядро перевантажене.
''')
nb.code(r'''
def draw_timer():
    fig, ax = canvas(16, 7.4, (13, 6))
    box(ax, 2.6, 5.4, 1.9, 1.1, ': (PSC + 1)', ORANGE, 11); box(ax, 6.2, 5.4, 2.6, 1.1, 'лічильник CNT', BLUE, 11); box(ax, 6.2, 3.6, 2.6, 0.9, 'ARR', VIOLET, 11)
    arrow(ax, (0.3, 5.95), (2.6, 5.95)); ax.text(1.4, 6.1, '$f_{TIM}$', ha='center', fontsize=12); arrow(ax, (4.5, 5.95), (6.2, 5.95)); ax.text(5.35, 6.1, '$f_{CNT}$', ha='center', fontsize=12)
    arrow(ax, (7.5, 4.5), (7.5, 5.4)); ax.text(7.65, 4.93, 'CNT = ARR?', va='center', fontsize=9.5, color=GRAY)
    arrow(ax, (8.8, 5.95), (10.6, 5.95)); box(ax, 10.6, 5.4, 4.6, 1.1, 'подія оновлення:\nпереривання, DMA, TRGO', RED, 10.5)
    for i, (y, n) in enumerate(((2.0, 'CCR1'), (0.4, 'CCR2'))):
        box(ax, 6.2, y, 2.6, 0.9, n, VIOLET, 11); arrow(ax, (8.8, y + 0.45), (10.0, y + 0.45)); box(ax, 10.0, y, 2.5, 0.9, 'порівняння\nCNT < CCR', GREEN, 9.5)
        ax.annotate('', (14.0, y + 0.45), (12.5, y + 0.45), arrowprops=dict(arrowstyle='<|-|>', color='#334155', lw=1.4)); ax.text(14.1, y + 0.45, f'вивід CH{i + 1}', va='center', fontsize=11)
    ax.text(3.4, 1.65, 'канали: вихід (порівняння)\nабо вхід (захоплення CNT)', ha='center', va='center', fontsize=10, color=GRAY)
    ax.text(12.0, 3.25, 'є ще CCR3 і CCR4', ha='center', fontsize=9.5, color=GRAY); ax.set_title('Спрощена будова таймера загального призначення'); plt.show()
draw_timer()
''')
nb.md(r'''
Частота подій оновлення

$$\boxed{\,f=\frac{f_{TIM}}{(PSC+1)(ARR+1)}\,}$$

Обидва «+1» з'являються тому, що лічба починається з нуля: якщо ARR = 9, лічильник проходить **десять** станів, 0…9.

### Які таймери є в STM32G431

| Таймер | Розрядність | Канали | Особливості |
|---|---|---|---|
| TIM1, TIM8 | 16 | 4 + комплементарні | мертвий час, аварійний вхід BKIN: силові перетворювачі та двигуни |
| TIM2 | **32** | 4 | довгі проміжки, частотомір |
| TIM3, TIM4 | 16 | 4 | загального призначення, енкодер |
| TIM15, TIM16, TIM17 | 16 | 2, 1, 1 | прості виходи з комплементарною парою |
| TIM6, TIM7 | 16 | немає | лише відлік: переривання, запуск ЦАП і АЦП |

Є також таймер зниженого споживання LPTIM1. Частота $f_{TIM}$ у нашому курсі дорівнює частоті ядра: 170 МГц після `clock_170mhz()` або 16 МГц без налаштування тактування (Лекція 7).

### Як вибрати PSC і ARR

Рівнянню задовольняє багато пар. Керуються двома міркуваннями:

1. **Для точності й плавного регулювання** ARR має бути якомога більшим, тобто PSC — найменшим, за якого ARR ще вміщується в регістр:
$$PSC=\left\lceil\frac{f_{TIM}}{f\cdot 65536}\right\rceil-1,\qquad ARR=\operatorname{round}\frac{f_{TIM}}{f\,(PSC+1)}-1 .$$
2. **Для зручності** обирають «круглий» такт лічильника, наприклад 1 мкс (PSC = 169 на 170 МГц). Тоді значення CCR — це мікросекунди.

**Приклад 1.** Потрібно 50 Гц на 170 МГц. Добуток $(PSC+1)(ARR+1)=3\,400\,000$. Найменше $PSC+1=\lceil3\,400\,000/65\,536\rceil=\lceil51{,}9\rceil=52$. Тоді $ARR+1=3\,400\,000/52\approx65\,384{,}6$ — не ціле, похибка близько 6 ppm. Якщо взяти $PSC+1=170$, то $ARR+1=20\,000$ точно, а такт дорівнює 1 мкс. Для сервоприводу другий варіант кращий.

### 🔬 Калькулятор PSC і ARR <a class="anchor" id="calc-psc"></a>

Калькулятор обчислює обидва варіанти. Мала похибка першого й нульова другого — типова картина для «незручних» чисел.
''')
nb.code(r'''
def psc_arr(ftim, f, bits=16):
    """Найбільша роздільність: найменший PSC. Повертає (PSC, ARR, фактична частота)."""
    psc = max(math.ceil(ftim/(f*2**bits) - 1e-12), 1); arr = max(round(ftim/f/psc), 2)
    return psc - 1, arr - 1, ftim/psc/arr

def psc_exact(ftim, f, bits=16):
    """Точна пара з найменшим PSC або None."""
    N = ftim/f
    if abs(N - round(N)) > 1e-9*N: return None
    N = round(N)
    for p in range(math.ceil(N/2**bits), min(N, 65536) + 1):
        if N % p == 0: return p - 1, N//p - 1, f
    return None

def psc_demo(ftim=170, f=50.0, bits=16):
    F = ftim*1e6
    for name, r in (('найбільша роздільність', psc_arr(F, f, bits)), ('точна пара', psc_exact(F, f, bits))):
        if r is None: print(f'{name:<24} немає: f_TIM/f не ділиться на цілі множники в межах регістрів'); continue
        print(f'{name:<24} PSC = {r[0]:>5}, ARR = {r[1]:>10}  →  {r[2]:.6g} Гц, похибка {(r[2]/f - 1)*1e6:+.2f} ppm, такт лічильника {(r[0] + 1)/F*1e9:.4g} нс')

interact(psc_demo, ftim=widgets.Dropdown(options=[16, 24, 72, 100, 170], value=170, description='f_TIM, МГц'),
         f=widgets.FloatText(value=50.0, description='f, Гц'), bits=widgets.Dropdown(options=[('TIM3 (16 біт)', 16), ('TIM2 (32 біти)', 32)], description='таймер'));
''')
nb.md(r'''
### ⚙️ Переривання за оновленням <a class="anchor" id="demo-update"></a>

Найпростіше застосування — періодична дія. TIM3 спрацьовує 2000 разів за секунду, обробник перемикає PB0. Тут налаштування виконує HAL, щоб показати відповідність: `Prescaler` — це PSC, `Period` — ARR.
''')
nb.c('update', r'''
#include "course.h"

TIM_HandleTypeDef htim3;

void TIM3_IRQHandler(void) { HAL_TIM_IRQHandler(&htim3); }        /* скидає UIF і викликає функцію нижче */

void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *h)
{
    if (h->Instance == TIM3) HAL_GPIO_TogglePin(GPIOB, GPIO_PIN_0);
}

int main(void)
{
    GPIO_InitTypeDef io = {0};
    HAL_Init();
    clock_170mhz();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    io.Pin = GPIO_PIN_0; io.Mode = GPIO_MODE_OUTPUT_PP; HAL_GPIO_Init(GPIOB, &io);

    htim3.Instance = TIM3;
    htim3.Init.Prescaler = 170 - 1;                   /* 170 МГц / 170 = 1 МГц: такт 1 мкс */
    htim3.Init.Period = 500 - 1;                      /* 500 мкс */
    htim3.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim3.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_Base_Init(&htim3) != HAL_OK) Error_Handler();
    HAL_NVIC_SetPriority(TIM3_IRQn, 5, 0);
    HAL_NVIC_EnableIRQ(TIM3_IRQn);
    HAL_TIM_Base_Start_IT(&htim3);
    while (1) { __WFI(); }
}
''', 'hal')
nb.code(r'''
mcu = Board(fw['update']).run(ms=12)
scope(mcu, ['PB0'], t1=5e-3, title='Обробник TIM3 перемикає PB0 кожні 500 мкс'); plt.show()
compare([('Частота подій = 2·f(PB0)', 170e6/170/500, 2*mcu.freq('PB0'), 'Гц')])
print(f'Завантаження ядра: {mcu.cpu_load():.2%}')
''', hidden=False)
nb.md(r'''
### ⚙️ Навіщо попереднє завантаження <a class="anchor" id="demo-preload"></a>

Регістри PSC, ARR і CCR мають «тіньові» копії, з якими насправді працює лічильник. Якщо попереднє завантаження ввімкнено (біт ARPE для ARR, OCxPE для CCRx), нове значення переходить у тіньовий регістр лише за подією оновлення. PSC буферизований завжди. Програма нижче підвищує частоту з 1 до 2 кГц у «незручний» момент, коли лічильник уже перевищив новий ARR.
''')
nb.c('preload', r'''
#include "stm32g4xx.h"
''' + AF + r'''
int main(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM3EN;
    (void)RCC->APB1ENR1;
    pin_af(GPIOA, 6, 2);                                  /* PA6 = TIM3_CH1 */
    TIM3->PSC = 16 - 1;                                   /* 16 МГц / 16: такт 1 мкс */
    TIM3->ARR = 1000 - 1;                                 /* 1 кГц */
    TIM3->CCR1 = 200;
    TIM3->CCMR1 = 6U << TIM_CCMR1_OC1M_Pos;               /* режим ШІМ 1 */
#ifdef PRELOAD
    TIM3->CCMR1 |= TIM_CCMR1_OC1PE;
    TIM3->CR1 = TIM_CR1_ARPE;
#endif
    TIM3->CCER = TIM_CCER_CC1E;                           /* увімкнути вихід */
    TIM3->EGR = TIM_EGR_UG;                               /* завантажити тіньові регістри */
    TIM3->SR = 0;
    TIM3->CR1 |= TIM_CR1_CEN;

    for (int n = 0; n < 3; n++) { while (!(TIM3->SR & TIM_SR_UIF)) { } TIM3->SR = 0; }
    while (TIM3->CNT < 700) { }                           /* CNT = 700 > 499 */
    TIM3->ARR = 500 - 1;                                  /* просимо 2 кГц */
    TIM3->CCR1 = 100;
    while (1) { __WFI(); }
}
''')
nb.code(r'''
a = Board(fw['preload']).run(ms=75); b = Board(build(src['preload'], defs=['PRELOAD'])).run(ms=75)
fig, ax = plt.subplots(2, 1, figsize=(10, 3.9), sharex=True)
scope(a, ['PA6'], ax=ax[0], title='Без попереднього завантаження: лічильник «проскочив» новий ARR'); scope(b, ['PA6'], ax=ax[1], title='З попереднім завантаженням'); ax[0].set_xlabel(''); plt.tight_layout(); plt.show()
gap = lambda m: max(y - x for x, y in zip(m.edges('PA6'), m.edges('PA6')[1:]))
compare([('Пауза без завантаження: 65536 мкс', 65.536, gap(a)*1e3, 'мс')]); print(f'Найдовший період із завантаженням: {gap(b)*1e3:.3f} мс')
''', hidden=False)
nb.md(r'''
Без завантаження лічильник на позначці 700 уже не зустрів ARR = 499 і рахував до кінця шкали, 65 535. Вихід на 65 мс «замовк». Для світлодіода це дрібниця, для двигуна чи силового перетворювача — аварія. Тому **попереднє завантаження вмикайте завжди**, коли значення змінюються під час роботи.
''')
nb.md(nb.box('mistake', 'забуте «мінус один»', r'''
Період ARR = 1000 дає 1001 такт: замість 1 кГц вийде 999 Гц. Похибка 0,1 % непомітна на світлодіоді, але годинник на такому таймері відстане на 86 с за добу. Записуйте `1000 - 1`: компілятор обчислить різницю сам, а читач побачить намір.
''') + '\n' + nb.box('note', 'перше оновлення та прапорець UIF', r'''
Нове значення PSC почне діяти лише після події оновлення. Щоб не чекати першого переповнення, її викликають програмно: `TIMx->EGR = TIM_EGR_UG;`. Ця дія встановлює прапорець UIF, тому його одразу скидають, інакше переривання спрацює негайно після дозволу. `HAL_TIM_Base_Init()` теж генерує UG.
'''))
nb.questions('основи таймера', [
    ('На 16 МГц потрібне переривання кожні 10 мс. Запропонуйте PSC і ARR.', '$(PSC+1)(ARR+1)=160\\,000$. Зручний варіант: PSC = 15 (такт 1 мкс), ARR = 9999. Найбільшу роздільність дає PSC + 1 = 4, ARR + 1 = 40 000; трійка не підходить, бо 160 000 на 3 не ділиться.'),
    ('Яку найдовшу паузу відміряє TIM3 і TIM2 на 170 МГц за один період?', 'TIM3: $65\\,536\\cdot65\\,536/170\\cdot10^6\\approx25{,}3$ с. TIM2 з 32-бітним ARR: ще в 65 536 разів більше — понад 19 діб.'),
    ('Чому таймер точніший за HAL_Delay() для сигналу 1 кГц?', '`HAL_Delay()` має крок 1 мс, залежить від переривань і тривалості решти циклу. Таймер перемикає вихід апаратно, з точністю до такту.')])

# ================================================================= 2
nb.md(r'''
---

# Широтно-імпульсна модуляція <a class="anchor" id="pwm"></a>

''' + nb.goals(['Пояснювати, як порівняння CNT і CCR утворює імпульси', 'Розрізняти вирівнювання за краєм і за центром', 'Обчислювати роздільність ШІМ у бітах']) + r'''
У режимі **порівняння** (output compare) таймер безперервно зіставляє CNT із CCRx. У режимі «ШІМ 1» вихід дорівнює 1, поки CNT < CCR, і 0 решту періоду. Коефіцієнт заповнення

$$D=\frac{CCR}{ARR+1}.$$

За CCR = 0 вихід постійно нульовий, за CCR > ARR — постійно одиничний. Інші режими, які задає поле OCxM: «ШІМ 2» (інверсний), установлення, скидання або перемикання виходу в момент збігу.

**Вирівнювання за краєм** (edge-aligned): лічильник рахує лише вгору, усі канали вмикаються одночасно на початку періоду. **Вирівнювання за центром** (center-aligned): лічильник іде вгору до ARR, потім униз до нуля. Імпульси всіх каналів симетричні відносно середини, тому фронти різних каналів рознесені в часі. Це зменшує пульсації струму й завади в багатофазних схемах. Період при цьому подвоюється:

$$f_{край}=\frac{f_{TIM}}{(PSC+1)(ARR+1)},\qquad f_{центр}=\frac{f_{TIM}}{2\,(PSC+1)\,ARR},\qquad D_{центр}=\frac{CCR}{ARR}.$$

### ⚙️ Вирівнювання за краєм і за центром <a class="anchor" id="demo-pwm"></a>
''')
nb.c('pwm', r'''
#include "course.h"
''' + AF + r'''
int main(void)
{
    HAL_Init();
    clock_170mhz();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    pin_af(GPIOA, 6, 2);                                             /* PA6 = TIM3_CH1 */
    pin_af(GPIOA, 7, 2);                                             /* PA7 = TIM3_CH2 */
#ifdef CENTER
    TIM3->CR1 = TIM_CR1_ARPE | TIM_CR1_CMS_0;                        /* лічба вгору-вниз */
    TIM3->ARR = 850;                                                 /* 170 МГц / (2·850) = 100 кГц */
    TIM3->CCR1 = 255;                                                /* 30 % */
    TIM3->CCR2 = 595;                                                /* 70 % */
#else
    TIM3->CR1 = TIM_CR1_ARPE;
    TIM3->ARR = 1700 - 1;                                            /* 170 МГц / 1700 = 100 кГц */
    TIM3->CCR1 = 510;
    TIM3->CCR2 = 1190;
#endif
    TIM3->CCMR1 = (6U << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE       /* обидва канали: ШІМ 1 */
                | (6U << TIM_CCMR1_OC2M_Pos) | TIM_CCMR1_OC2PE;
    TIM3->CCER = TIM_CCER_CC1E | TIM_CCER_CC2E;
    TIM3->EGR = TIM_EGR_UG;
    TIM3->CR1 |= TIM_CR1_CEN;
    while (1) { __WFI(); }
}
''', 'hal')
nb.code(r'''
e = Board(fw['pwm']).run(us=700); c = Board(build(src['pwm'], hal=True, defs=['CENTER'])).run(us=700)
fig, ax = plt.subplots(1, 2, figsize=(13, 3.2))
for q, m, t in ((ax[0], e, 'Вирівнювання за краєм'), (ax[1], c, 'Вирівнювання за центром')):
    r = [x for x in m.edges('PA7') if x > 0.5e-3][0]; scope(m, ['PA6', 'PA7'], t0=r - 5e-6, t1=r + 27e-6, ax=q, title=t, names={'PA6': 'CH1, 30 %', 'PA7': 'CH2, 70 %'})
plt.tight_layout(); plt.show(); t0 = 0.3e-3
compare([('край: частота', 100e3, e.freq('PA6', t0), 'Гц'), ('край: D каналу 1', 0.3, e.duty('PA6', t0), ''), ('край: D каналу 2', 0.7, e.duty('PA7', t0), ''),
         ('центр: частота', 100e3, c.freq('PA6', t0), 'Гц'), ('центр: D каналу 1', 0.3, c.duty('PA6', t0), ''), ('центр: D каналу 2', 0.7, c.duty('PA7', t0), '')])
''', hidden=False)
nb.md(r'''
### Роздільність чи частота

Кількість різних значень заповнення дорівнює числу тактів у періоді. Виразимо її в бітах:

$$n=\log_2(ARR+1)=\log_2\frac{f_{TIM}}{(PSC+1)\,f_{ШІМ}} .$$

На 170 МГц за частоти 100 кГц маємо 1700 рівнів, тобто 10,7 біта; за 1 МГц — лише 170 рівнів (7,4 біта). **Подвоєння частоти ШІМ коштує один біт роздільності**, вирівнювання за центром за тієї самої частоти — ще один. PSC для ШІМ тримають рівним нулю, доки ARR вміщується в 16 бітів.

### 🔬 Частота чи роздільність <a class="anchor" id="model-pwm"></a>

Задайте частоту ШІМ та бажану напругу. Модель округлює CCR до цілого й показує найближчу досяжну середню напругу.
''')
nb.code(r'''
def pwm_demo(f_kHz=1000, U=1.234, center=False):
    F = 170e6; N = round(F/(f_kHz*1e3)/(2 if center else 1)); ccr = round(U/3.3*N); T = 1/(f_kHz*1e3); real = ccr/N*3.3
    fig, ax = plt.subplots(1, 2, figsize=(12.5, 3.8), gridspec_kw=dict(width_ratios=[1.5, 1])); t = np.linspace(0, 2*T, 4000); ph = (t % T)/T
    cnt = N*(1 - np.abs(2*ph - 1)) if center else np.floor(ph*N); u = np.where((cnt < ccr), 3.3, 0)
    ax[0].plot(t*1e6, cnt/N*3.3, color=GRAY, lw=1.2, label='CNT (у масштабі)'); ax[0].plot(t*1e6, u, color=BLUE, label='вихід'); ax[0].axhline(real, color=RED, ls='--', label='середнє'); ax[0].set_ylim(-0.15, 4.6); ax[0].legend(loc='upper center', ncol=3, fontsize=9); ax[0].set_xlabel('t, мкс'); ax[0].set_ylabel('u, В'); ax[0].set_title(f'ARR = {N if center else N - 1}, CCR = {ccr}')
    fr = np.logspace(3, 7, 200); ax[1].semilogx(fr/1e3, np.log2(F/fr), color=BLUE, label='край'); ax[1].semilogx(fr/1e3, np.log2(F/fr/2), color=GREEN, label='центр'); ax[1].plot(f_kHz, math.log2(N), 'o', color=RED, ms=9); ax[1].set_xlabel('f ШІМ, кГц'); ax[1].set_ylabel('роздільність, біт'); ax[1].legend(loc='upper right', fontsize=10); ax[1].set_title(f'{math.log2(N):.1f} біта, крок {3300/N:.2f} мВ')
    plt.tight_layout(); plt.show(); print(f'Хотіли {U:.3f} В, отримали {real:.3f} В (похибка {(real - U)*1e3:+.1f} мВ)')

interact(pwm_demo, f_kHz=widgets.SelectionSlider(options=[10, 20, 50, 100, 200, 500, 1000, 2000, 5000], value=1000, description='f, кГц', continuous_update=False),
         U=widgets.FloatSlider(value=1.234, min=0, max=3.3, step=0.001, readout_format='.3f', description='U, В', continuous_update=False), center=widgets.Checkbox(value=False, description='за центром'));
''')
nb.md(nb.box('practice', 'яку частоту ШІМ обрати', r'''
Світлодіод: від 200 Гц, щоб око не помічало мерехтіння, а для відеозйомки — кілька кілогерців. Колекторний двигун: 16–25 кГц — вище від порога чутності. Імпульсні перетворювачі: 100 кГц і більше, межу ставлять втрати на перемикання транзисторів. Аналоговий вихід через RC-фільтр: якомога вища, доки вистачає роздільності.
'''))
nb.questions('ШІМ', [
    ('ARR = 99, CCR = 100. Який сигнал на виході в режимі «ШІМ 1»?', 'Постійна одиниця: умова CNT < CCR виконується завжди, адже CNT не перевищує 99.'),
    ('Потрібна роздільність 12 біт. Яка найбільша частота ШІМ на 170 МГц з вирівнюванням за краєм?', '$170\\cdot10^6/4096\\approx41{,}5$ кГц.'),
    ('Чому канали одного таймера завжди мають однакову частоту?', 'Вони порівнюють власні CCR з **одним** спільним лічильником. Для іншої частоти потрібен інший таймер.'),
    ('Змінили CCR посеред періоду без попереднього завантаження. Що може статися?', 'Якщо нове значення менше за поточний CNT, а старе — більше, імпульс цього періоду обірветься; якщо навпаки — з\'явиться другий імпульс або вихід пропустить збіг. З OCxPE зміна набуває чинності лише на межі періоду.')])

# ================================================================= 3
nb.md(r'''
---

# Застосування ШІМ <a class="anchor" id="apply"></a>

''' + nb.goals(['Розраховувати RC-фільтр для отримання аналогової напруги', 'Формувати сигнал керування сервоприводом', 'Керувати яскравістю з урахуванням особливостей зору']) + r'''
### ШІМ і RC-фільтр як ЦАП

Середнє значення ШІМ-сигналу дорівнює $D\,V_{DD}$. RC-фільтр пропускає це повільне середнє і ослаблює частоту перемикання. Поки $T\ll RC$, напруга на конденсаторі змінюється майже лінійно, і розмах пульсацій

$$\boxed{\,\Delta U\approx\frac{V_{DD}\,D(1-D)\,T}{RC}\,}$$

найбільший за $D=0{,}5$. Водночас фільтр ослаблює й корисний сигнал: на частоті $f_c=1/(2\pi RC)$ — у $\sqrt2$ разів. Тому частоту ШІМ беруть на один-два порядки вищою за смугу сигналу, а $f_c$ — між ними.
''')
nb.code(r'''
d = schemdraw.Drawing(fontsize=12, unit=2.4)
d.add(elm.Dot(open=True).at((0, 2.2)).label('PA6\nTIM3_CH1', loc='left')); d.add(elm.Resistor().endpoints((0, 2.2), (3, 2.2)).label('R 2,2 кОм')); d.add(elm.Dot().at((3, 2.2)))
d.add(elm.Capacitor().endpoints((3, 2.2), (3, 0)).label('C 22 нФ', loc='bottom')); d.add(elm.Ground().at((3, 0))); d.add(elm.Line().endpoints((3, 2.2), (4.6, 2.2))); d.add(elm.Dot(open=True).at((4.6, 2.2)).label('$u_{вих}$', loc='right'))
d.draw()
''')
nb.md(r'''
**Приклад 2.** $R=2{,}2$ кОм, $C=22$ нФ, $f_{ШІМ}=100$ кГц. Стала часу $RC=48{,}4$ мкс, $f_c=3{,}29$ кГц. Пульсації за $D=0{,}5$: $\Delta U=3{,}3\cdot0{,}25\cdot10/48{,}4\approx0{,}17$ В. Синусоїда 1 кГц ослабиться до $1/\sqrt{1+(1/3{,}29)^2}\approx0{,}957$. Пульсації зменшує другий такий самий каскад або вища частота ШІМ.

### ⚙️ ШІМ і RC-фільтр замість ЦАП <a class="anchor" id="demo-dac"></a>

Переривання таймера щоперіоду записує в CCR1 наступний відлік синусоїди з таблиці на 100 значень: $100\text{ кГц}/100=1$ кГц. Перші 100 періодів (1 мс) заповнення стале, 50 %, — для перевірки формули пульсацій. Емулятор видає моменти перемикання PA6, а напругу на конденсаторі обчислюємо точно за експонентами між ними.
''')
nb.c('pwmdac', r'''
#include "course.h"
#include <math.h>
''' + AF + r'''
#define N 100U
static uint16_t wave[N];

void TIM3_IRQHandler(void)
{
    static uint32_t i, start;
    TIM3->SR = 0;
    if (start < 100U) { start++; return; }                /* 1 мс сталого заповнення */
    TIM3->CCR1 = wave[i];                                 /* набуде чинності з наступного періоду */
    if (++i == N) i = 0;
}

int main(void)
{
    HAL_Init();
    clock_170mhz();
    HAL_SuspendTick();
    for (uint32_t i = 0; i < N; i++)
        wave[i] = (uint16_t)lroundf(850.0f + 700.0f * sinf(6.2831853f * (float)i / (float)N));
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    pin_af(GPIOA, 6, 2);
    TIM3->ARR = 1700 - 1;                                 /* 100 кГц */
    TIM3->CCR1 = 850;
    TIM3->CCMR1 = (6U << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE;
    TIM3->CCER = TIM_CCER_CC1E;
    TIM3->EGR = TIM_EGR_UG;
    TIM3->SR = 0;
    TIM3->DIER = TIM_DIER_UIE;
    NVIC_EnableIRQ(TIM3_IRQn);
    TIM3->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    while (1) { __WFI(); }
}
''', 'hal')
nb.code(r'''
def rc_filter(trace, RC, t, stages=1):
    """Відгук RC-ланки (каскади розв'язано) на сигнал 0/3,3 В із журналу фронтів; t — рівномірна сітка."""
    T = np.array([x for x, _ in trace]); V = 3.3*np.array([v for _, v in trace], float); n = len(t); dt = t[1] - t[0]
    cum = np.concatenate([[0], np.cumsum(V[:-1]*np.diff(T))]); I = lambda x: (lambda k: cum[k] + V[k]*(x - T[k]))(np.clip(np.searchsorted(T, x, 'right') - 1, 0, None))
    u = np.diff(I(np.append(t, t[-1] + dt)))/dt              # середнє входу на кожному кроці
    for _ in range(stages):
        y = np.empty(n); s = 0.0; k = 1 - math.exp(-dt/RC)
        for i in range(n): s += (u[i] - s)*k; y[i] = s
        u = y
    return u

mcu = Board(fw['pwmdac']).run(ms=4); RC = 2200*22e-9; t = np.arange(0, 4e-3, 0.1e-6)
u1, u2 = rc_filter(mcu.trace('PA6'), RC, t), rc_filter(mcu.trace('PA6'), RC, t, 2)
fig, ax = plt.subplots(1, 2, figsize=(13, 4)); ax[0].plot(t*1e3, u1, color=BLUE, lw=1, label='один каскад RC'); ax[0].plot(t*1e3, u2, color=RED, lw=1.6, label='два каскади'); ax[0].set_ylim(0, 3.9); ax[0].legend(loc='upper center', ncol=2)
ax[0].set_xlabel('t, мс'); ax[0].set_ylabel('u, В'); ax[0].set_title('Синусоїда 1 кГц з ШІМ'); q = (t > 0.8e-3) & (t < 0.84e-3); ax[1].plot((t[q] - 0.8e-3)*1e6, u1[q], color=BLUE); ax[1].plot((t[q] - 0.8e-3)*1e6, u2[q], color=RED); ax[1].set_xlabel('t, мкс'); ax[1].set_title('Пульсації за сталого D = 0,5'); plt.tight_layout(); plt.show()
s = t > 2e-3; amp = lambda u: abs(2*np.mean((u[s] - u[s].mean())*np.exp(-2j*np.pi*1e3*t[s])))
compare([('Пульсації, один каскад', 3.3*0.25*10e-6/RC*1e3, np.ptp(u1[q])*1e3, 'мВ'), ('Амплітуда 1 кГц', 3.3*700/1700/math.hypot(1, 2*np.pi*1e3*RC), amp(u1), 'В')])
print(f'Пульсації після двох каскадів: {np.ptp(u2[q])*1e3:.1f} мВ')
''', hidden=False)
nb.md(r'''
Обчислені каскади вважаємо розв'язаними (між ними повторювач на операційному підсилювачі); без нього другий каскад навантажував би перший. Так само отримують **амплітудну модуляцію**: якщо CCR змінювати за законом повідомлення, амплітуда основної гармоніки ШІМ-сигналу дорівнює $\frac{2V_{DD}}{\pi}\sin(\pi D)$, а смуговий фільтр залишає лише несівну. Цей принцип використовують ключові передавачі середніх хвиль.

### Сервопривід

Модельний сервопривід очікує імпульс кожні 20 мс (50 Гц), тривалість якого задає кут: зазвичай 1 мс — одне крайнє положення, 1,5 мс — середина, 2 мс — друге. Діапазон різниться між моделями, тож його калібрують. Зручний такт — 1 мкс: PSC = 169, ARR = 19 999, а CCR — це тривалість у мікросекундах.

### ⚙️ Сервопривід <a class="anchor" id="demo-servo"></a>
''')
nb.c('servo', r'''
#include "course.h"

TIM_HandleTypeDef htim3;

static void servo_set(uint32_t deg)                       /* 0…180° → 1000…2000 мкс */
{
    if (deg > 180U) deg = 180U;
    __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, 1000U + deg * 1000U / 180U);
}

int main(void)
{
    static const uint8_t angle[4] = { 0, 90, 180, 45 };
    GPIO_InitTypeDef io = {0};
    TIM_OC_InitTypeDef oc = {0};

    HAL_Init();
    clock_170mhz();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    io.Pin = GPIO_PIN_6; io.Mode = GPIO_MODE_AF_PP; io.Alternate = GPIO_AF2_TIM3;
    HAL_GPIO_Init(GPIOA, &io);

    htim3.Instance = TIM3;
    htim3.Init.Prescaler = 170 - 1;                       /* такт 1 мкс */
    htim3.Init.Period = 20000 - 1;                        /* 20 мс */
    htim3.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_PWM_Init(&htim3) != HAL_OK) Error_Handler();
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 1000;
    if (HAL_TIM_PWM_ConfigChannel(&htim3, &oc, TIM_CHANNEL_1) != HAL_OK) Error_Handler();
    HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);
    for (uint32_t i = 0; ; i = (i + 1U) % 4U) {
        servo_set(angle[i]);
        HAL_Delay(19);
    }
}
''', 'hal')
nb.code(r'''
mcu = Board(fw['servo']).run(ms=88); r, f = mcu.edges('PA6'), mcu.edges('PA6', False); w = [(b - a)*1e6 for a, b in zip(r, f)]
scope(mcu, ['PA6'], title='Сигнал сервоприводу: ' + ' → '.join(f'{x:.0f} мкс' for x in w)); plt.show()
compare([('Частота', 50, mcu.freq('PA6'), 'Гц'), ('Імпульс для 180°', 2000, max(w), 'мкс')])
''', hidden=False)
nb.md(r'''
Для наочності кут змінюється щоперіоду; справжній механізм потребує на поворот десятих часток секунди.

### Триколірний світлодіод

RGB-світлодіод — це три діоди в одному корпусі. Три канали одного таймера (PA6, PA7, PB0) задають їхні яскравості, кожен через власний резистор. Лінійна зміна заповнення сприймається нерівномірно: око приблизно степенево реагує на світловий потік. Тому бажану яскравість $b$ (0…1) перераховують із **гамма-корекцією**: $D=b^{2{,}2}$. Половині видимої яскравості відповідає лише $0{,}5^{2{,}2}\approx22$ % заповнення. Значення зберігають у таблиці на 256 елементів.
''')
nb.md(nb.box('mistake', 'живлення сервоприводу від плати', r'''
Сервопривід споживає сотні міліампер, а під час зрушення — ще більше. Якщо живити його від виводу 5 В плати, напруга просідає, МК скидається, і здається, що «програма зависає, коли мотор рухається». Живіть привід від окремого джерела, але **з'єднайте землі** — інакше імпульси керування не матимуть спільного рівня.
'''))
nb.questions('застосування ШІМ', [
    ('Частоту ШІМ підвищили вдесятеро, RC не змінили. Що станеться з пульсаціями та роздільністю?', 'Пульсації зменшаться вдесятеро, роздільність — приблизно на $\\log_2 10\\approx3{,}3$ біта.'),
    ('Скільки різних положень задає таймер із тактом 1 мкс для діапазону 1–2 мс?', '1000 кроків, тобто 0,18° на крок — точніше за механіку більшості приводів.'),
    ('Чому вихід «ШІМ + RC» не можна навантажити резистором 1 кОм?', 'Разом з $R=2{,}2$ кОм він утворить дільник, і напруга впаде більш ніж утричі. Потрібен повторювач на операційному підсилювачі.')])

# ================================================================= 4
nb.md(r'''
---

# Комплементарні виходи та мертвий час <a class="anchor" id="deadtime"></a>

''' + nb.goals(['Пояснювати наскрізний струм півмоста', 'Обчислювати код DTG для потрібного мертвого часу', 'Не забувати біт MOE']) + r'''
Півміст із двох транзисторів почергово під'єднує навантаження до живлення й до землі. Якщо обидва транзистори хоча б на мить відкриті разом, джерело замкнене накоротко — тече **наскрізний струм**. Реальний транзистор закривається не миттєво, тому між вимкненням одного та ввімкненням другого вставляють паузу — **мертвий час** (dead time). Таймери TIM1 і TIM8 формують обидва сигнали, CHx та CHxN, і паузу між ними апаратно.
''')
nb.code(r'''
d = schemdraw.Drawing(fontsize=12, unit=2)
L = lambda *p: [d.add(elm.Line().endpoints(a, b)) for a, b in zip(p[:-1], p[1:])]
ic = d.add(elm.Ic(pins=[elm.IcPin(name='PA8 CH1', side='left', pos=0.8), elm.IcPin(name='PB13 CH1N', side='left', pos=0.2), elm.IcPin(name='HO', side='right', pos=0.8), elm.IcPin(name='LO', side='right', pos=0.2)], size=(4.2, 4.4)).at((0, 0)).label('драйвер', loc='top', ofst=0.2))
h = d.add(elm.NFet(bulk=False).reverse().at((8, 5.6)).anchor('drain').theta(0)); l = d.add(elm.NFet(bulk=False).reverse().at((8, 1.85)).anchor('drain').theta(0))
d.add(elm.Vdd().at(h.drain).label('+U')); L(h.source, l.drain); d.add(elm.Ground().at(l.source)); 
for pin, g in ((ic.HO, h.gate), (ic.LO, l.gate)): L(pin, (5.6, pin[1]), (5.6, g[1]), g)
y = 3.0; d.add(elm.Dot().at((8, y))); d.add(elm.Inductor().endpoints((8, y), (11.4, y)).label('навантаження', ofst=0.25)); d.add(elm.Dot(open=True).at((11.4, y)))
d.draw()
''')
nb.md(r'''
Тривалість паузи задає поле DTG регістра BDTR. Для значень до 127 (без додаткового поділу частоти) діє проста формула $t_{м}=DTG/f_{TIM}$: на 170 МГц крок становить 5,9 нс, найбільше значення — 747 нс. Старші коди вмикають грубіші кроки.

**Приклад 3.** Транзистор закривається за 60 нс, із запасом потрібно 100 нс: $DTG=100\cdot10^{-9}\cdot170\cdot10^6=17$.

Мертвий час «з'їдає» частину імпульсу: кожен вихід вмикається із запізненням $t_м$, тож за частоти $f$ втрачається частка $t_м f$ — для 100 нс і 100 кГц це 1 %.
''')
nb.c('deadtime', r'''
#include "course.h"
''' + AF + r'''
int main(void)
{
    HAL_Init();
    clock_170mhz();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_TIM1_CLK_ENABLE();
    pin_af(GPIOA, 8, 6);                                  /* PA8 = TIM1_CH1 */
    pin_af(GPIOB, 13, 6);                                 /* PB13 = TIM1_CH1N */
    TIM1->ARR = 1700 - 1;                                 /* 100 кГц */
    TIM1->CCR1 = 850;                                     /* 50 % */
    TIM1->CCMR1 = (6U << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE;
    TIM1->CCER = TIM_CCER_CC1E | TIM_CCER_CC1NE;          /* обидва виходи */
    TIM1->BDTR = 17U << TIM_BDTR_DTG_Pos;                 /* 17 тактів = 100 нс */
    TIM1->BDTR |= TIM_BDTR_MOE;                           /* головний дозвіл виходів */
    TIM1->EGR = TIM_EGR_UG;
    TIM1->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    while (1) { __WFI(); }
}
''', 'hal')
nb.code(r'''
mcu = Board(fw['deadtime']).run(us=600); a, b = 'PA8', 'PB13'; t0 = 0.4e-3
r = mcu.edges(a, t0=t0)[1]; f = mcu.edges(a, False, t0=r)[0]
fig, ax = plt.subplots(1, 2, figsize=(13, 3)); nm = {a: 'CH1', b: 'CH1N'}
scope(mcu, [a, b], t0=r - 2e-6, t1=r + 20e-6, ax=ax[0], names=nm, title='Два періоди'); scope(mcu, [a, b], t0=f - 0.15e-6, t1=f + 0.35e-6, ax=ax[1], names=nm, title='Спад CH1 крупним планом'); plt.tight_layout(); plt.show()
off = max(t for t in mcu.edges(b, False) if t <= r); on = min(t for t in mcu.edges(b) if t >= f)
compare([('Мертвий час перед CH1', 17/170e6*1e9, (r - off)*1e9, 'нс'), ('Мертвий час перед CH1N', 17/170e6*1e9, (on - f)*1e9, 'нс'), ('D каналу CH1 = 0,5 − tм·f', 0.5 - 100e-9*100e3, mcu.duty(a, t0), '')])
''', hidden=False)
nb.md(nb.box('mistake', 'TIM1 рахує, а на виході тиша', r'''
У таймерів TIM1, TIM8, TIM15–TIM17 є головний дозвіл виходів — біт **MOE** у BDTR. Без нього лічильник працює, переривання виникають, а виводи мовчать. `HAL_TIM_PWM_Start()` установлює MOE сама. Біт потрібен для безпеки: сигнал аварії на вході BKIN скидає його апаратно, і транзистори закриваються за лічені наносекунди, навіть якщо програма зависла.
'''))
nb.questions('мертвий час', [
    ('Який DTG потрібен для 500 нс на 170 МГц?', '$500\\cdot10^{-9}\\cdot170\\cdot10^6=85$ — менше за 128, тож проста формула діє.'),
    ('Чому не взяти мертвий час «із великим запасом», 5 мкс?', 'Протягом паузи струм навантаження тече крізь діоди транзисторів з більшими втратами, а форма вихідної напруги спотворюється. На 100 кГц 5 мкс — це половина періоду.'),
    ('Навіщо апаратний вхід аварії, якщо є переривання?', 'Він спрацьовує без участі ядра: за наносекунди й навіть тоді, коли програма зависла або переривання заборонені.')])

# ================================================================= 5
nb.md(r'''
---

# Захоплення входу та вимірювання частоти <a class="anchor" id="capture"></a>

''' + nb.goals(['Вимірювати період і тривалість імпульсу апаратним захопленням', 'Порівнювати методи лічби за час воріт і вимірювання періоду', 'Обирати метод для заданого діапазону частот']) + nb.concepts([
    ('Захоплення входу (input capture)', 'За фронтом сигналу поточне значення CNT копіюється в CCRx'),
    ('Режим ШІМ-входу (PWM input)', 'Два канали слухають один вивід: перший ловить наростання, другий — спад'),
    ('Час воріт $T_в$ (gate time)', 'Проміжок, протягом якого рахують імпульси'),
    ('Похибка дискретизації', 'Невизначеність ±1 імпульс або ±1 такт лічильника')]) + r'''
Для вимірювання моментів фронтів програмі не потрібно «встигати»: таймер сам запам'ятовує CNT у CCRx. Різниця двох захоплених значень — це проміжок у тактах, незалежно від затримки обробника. Різницю беззнакових чисел тієї ж розрядності, що й лічильник, беруть за модулем, тому одне переповнення їй не шкодить.

### ⚙️ Період і тривалість імпульсу <a class="anchor" id="demo-pwmin"></a>

У режимі ШІМ-входу фронт наростання не лише захоплює лічильник, а й **скидає** його (режим веденого «Reset»). Тому CCR1 одразу містить період, а CCR2 — тривалість імпульсу. На PA6 подаємо сигнал зовнішнього генератора: 12,5 кГц, 30 %.
''')
nb.c('pwmin', r'''
#include "course.h"
''' + AF + r'''
volatile uint32_t period, width;

void TIM3_IRQHandler(void)
{
    if (TIM3->SR & TIM_SR_CC1IF) {
        period = TIM3->CCR1;                              /* читання CCR1 скидає CC1IF */
        width = TIM3->CCR2;
    }
}

int main(void)
{
    HAL_Init();
    clock_170mhz();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM3_CLK_ENABLE();
    pin_af(GPIOA, 6, 2);                                  /* PA6 = TIM3_CH1 (вхід TI1) */
    TIM3->ARR = 0xFFFF;
    TIM3->CCMR1 = (1U << TIM_CCMR1_CC1S_Pos)              /* канал 1 ← TI1 */
                | (2U << TIM_CCMR1_CC2S_Pos);             /* канал 2 ← теж TI1 */
    TIM3->CCER = TIM_CCER_CC1E                            /* канал 1: наростання */
               | TIM_CCER_CC2E | TIM_CCER_CC2P;           /* канал 2: спад */
    TIM3->SMCR = (5U << TIM_SMCR_TS_Pos)                  /* джерело — TI1FP1 */
               | (4U << TIM_SMCR_SMS_Pos);                /* режим скидання лічильника */
    TIM3->DIER = TIM_DIER_CC1IE;
    NVIC_EnableIRQ(TIM3_IRQn);
    TIM3->CR1 = TIM_CR1_CEN;
    while (1) { __WFI(); }
}
''', 'hal')
nb.code(r'''
mcu = Board(fw['pwmin']); mcu.square('PA6', 12.5e3, 0.3, t=0.5e-3); mcu.run(ms=1.5)
P, W = mcu.var('period'), mcu.var('width'); print(f'CCR1 = {P}, CCR2 = {W} {noun(W, "такт")} по {1e9/170e6:.2f} нс')
compare([('Частота = 170 МГц / CCR1', 12.5e3, 170e6/P, 'Гц'), ('D = CCR2 / CCR1', 0.3, W/P, '')])
''', hidden=False)
nb.md(r'''
У справжньому таймері скидання лічильника після фронту триває кілька тактів синхронізації, тож значення може відрізнятися на 1–2 такти. Для 16-бітного TIM3 без попереднього дільника період не може перевищувати 65 536 тактів (385 мкс, тобто від 2,6 кГц); для нижчих частот збільшують PSC або беруть 32-бітний TIM2.

### Два методи вимірювання частоти

**Метод воріт** (пряма лічба). Рахуємо фронти $N$ за сталий час $T_в$: $f=N/T_в$. Межі воріт не збігаються з фронтами, тому можлива похибка ±1 імпульс:

$$\delta_в=\pm\frac{1}{f\,T_в}\qquad\text{— мала на високих частотах.}$$

**Метод періоду** (зворотна лічба). Міряємо один період у тактах: $f=f_{TIM}/M$. Похибка ±1 такт:

$$\delta_п=\pm\frac{f}{f_{TIM}}\qquad\text{— мала на низьких частотах.}$$

Похибки однакові на частоті

$$f_0=\sqrt{\frac{f_{TIM}}{T_в}} .$$

Для $f_{TIM}=170$ МГц і $T_в=1$ с $f_0\approx13$ кГц. У діапазоні 100 Гц…10 кГц кращий метод періоду, на сотнях кілогерців і вище — метод воріт. Є й третій шлях: виміряти тривалість **багатьох** цілих періодів, $f=N f_{TIM}/M$. Похибка $\pm1/(f_{TIM}T)$ залежить лише від загального часу вимірювання $T$, а не від частоти. Так побудовано сучасні частотоміри (reciprocal counter).

До будь-якої з цих похибок додається похибка генератора МК: з HSI16 вона становить до 1 %, з кварцом — десятки ppm. Точніше за власний годинник частотомір бути не може.

### ⚙️ Два частотоміри <a class="anchor" id="demo-freq"></a>

Обидва методи використовують TIM2 і вхід PA0. У методі воріт сигнал сам тактує лічильник (режим зовнішнього тактування), а ворота 10 мс відміряє SysTick. У методі періоду лічильник рахує 170 МГц, а захоплюються два сусідні фронти.
''')
nb.c('fmeter', r'''
#include "course.h"
''' + AF + r'''
#define GATE_MS 10U
volatile uint32_t count, done;
static volatile uint32_t first;

#ifdef BY_PERIOD
void TIM2_IRQHandler(void)                                /* фронт на вході */
{
    static uint32_t n;
    uint32_t now = TIM2->CCR1;                            /* читання скидає прапорець CC1IF */
    if (n++ == 1U) { count = now - first; done = 1; TIM2->DIER = 0; }
    first = now;
}
#else
void SysTick_Handler(void)                                /* час воріт минув */
{
    count = TIM2->CNT - first;                            /* кількість імпульсів */
    SysTick->CTRL = 0;
    done = 1;
}
#endif

int main(void)
{
    HAL_Init();
    clock_170mhz();
    SysTick->CTRL = 0;                                    /* відлік часу HAL більше не потрібен */
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    pin_af(GPIOA, 0, 1);                                  /* PA0 = TIM2_CH1 */
    TIM2->CCMR1 = 1U << TIM_CCMR1_CC1S_Pos;               /* канал 1 ← TI1 */
#ifdef BY_PERIOD
    TIM2->CCER = TIM_CCER_CC1E;                           /* захоплення за наростанням */
    TIM2->DIER = TIM_DIER_CC1IE;
    NVIC_EnableIRQ(TIM2_IRQn);
    TIM2->CR1 = TIM_CR1_CEN;                              /* рахує 170 МГц */
#else
    TIM2->SMCR = (5U << TIM_SMCR_TS_Pos) | (7U << TIM_SMCR_SMS_Pos);   /* лічити фронти TI1 */
    TIM2->CR1 = TIM_CR1_CEN;
    SysTick_Config(SystemCoreClock / 1000U * GATE_MS);    /* відкрити ворота */
    first = TIM2->CNT;
#endif
    while (1) { __WFI(); }
}
''', 'hal')
nb.code(r'''
per = build(src['fmeter'], hal=True, defs=['BY_PERIOD']); Tg, F = 10e-3, 170e6; res = []
print(f"{'f, Гц':>9} | {'ворота 10 мс':>13}{'похибка':>10}{'межа':>9} | {'період':>11}{'похибка':>11}{'межа':>10}")
for f in (137, 1371, 13.74e3, 137.37e3, 1.01373e6):
    v = []
    for q, conv in ((fw['fmeter'], lambda n: n/Tg), (per, lambda n: F/n)):
        m = Board(q); m.square('PA0', f, 0.5, t=0.013e-3)
        while not m.var('done'): m.run(ms=1)
        v.append(conv(m.var('count')))
    g, p = v; res.append((f, abs(g/f - 1), abs(p/f - 1)))
    print(f'{f:>9.0f} | {g:>13.0f}{(g/f - 1)*100:>+9.2f} %{100/(f*Tg):>7.2g} % | {p:>11.4f}{(p/f - 1)*100:>+10.5f} %{100*f/F:>8.2g} %')
print(f'Рівні похибки — на частоті f0 = {math.sqrt(F/Tg)/1e3:.0f} кГц (ворота 10 мс)')
''', hidden=False)
nb.md(r'''
Усі виміряні похибки не перевищують теоретичних меж. На 137 Гц ворота 10 мс вміщують лише один або два імпульси, і результат практично непридатний, а метод періоду дає сім правильних цифр. На частотах близько мегагерца картина обернена.

### 🔬 Який метод точніший <a class="anchor" id="model-freq"></a>
''')
nb.code(r'''
def fm_demo(Tg=10, ftim=170, mark=5000.0):
    f = np.logspace(1, 7.3, 300); T = Tg*1e-3; F = ftim*1e6; f0 = math.sqrt(F/T)
    fig, ax = plt.subplots(figsize=(9.5, 4.6)); ax.loglog(f, 100/(f*T), color=BLUE, label='метод воріт'); ax.loglog(f, 100*f/F, color=RED, label='метод періоду'); q = f*T >= 1
    ax.loglog(f[q], np.full(q.sum(), 100/(F*T)), color=GREEN, label='багато періодів за той самий час'); ax.axhline(2e-3, color=GRAY, ls=':'); ax.text(12, 2.6e-3, 'кварц 20 ppm', fontsize=9.5, color=GRAY)
    for x, y1, y2, _ in [(a, b, c, 0) for a, b, c in res] if (Tg, ftim) == (10, 170) else []: ax.plot(x, max(y1*100, 1e-6), 'o', color=BLUE); ax.plot(x, max(y2*100, 1e-6), 's', color=RED)
    ax.axvline(mark, color=ORANGE, lw=1.2, ls='--'); ax.set_ylim(1e-6, 1e3); ax.set_xlim(10, 2e7); ax.set_xlabel('f, Гц'); ax.set_ylabel('похибка, %'); ax.legend(loc='upper center', bbox_to_anchor=(0.5, 1.13), ncol=3, frameon=False, fontsize=10); plt.show()
    print(f'f0 = {f0:.4g} Гц. На {mark:g} Гц: ворота ±{100/(mark*T):.2g} %, період ±{100*mark/F:.2g} %, багато періодів ±{100/(F*T):.2g} %')

interact(fm_demo, Tg=widgets.SelectionSlider(options=[1, 10, 100, 1000], value=10, description='T воріт, мс'), ftim=widgets.Dropdown(options=[1, 16, 170], value=170, description='f_TIM, МГц'),
         mark=widgets.SelectionSlider(options=[100, 1000, 5000, 10000, 100000, 1000000], value=5000, description='f, Гц'));
''')
nb.md(r'''
Точки — результати емулятора з попередньої комірки: вони лежать не вище від своїх граничних ліній (збіг може бути й випадково точнішим).
''')
nb.md(nb.box('practice', 'сигнал для входу таймера', r'''
Вхід таймера розуміє лише логічні рівні. Синусоїду з приймача спершу перетворюють на прямокутні імпульси компаратором із гістерезисом; у STM32G4 він є всередині кристала. Без гістерезису шум на повільному фронті дає зайві перемикання, і частота «зростає». Від коротких завад захищає цифровий фільтр входу (поле ICxF), який вимагає кількох однакових відліків поспіль. Якщо фронти йдуть надто часто для обробника, дільник ICxPSC лишає захоплення за кожним 2-м, 4-м або 8-м фронтом. Частоту, зависоку для самого входу таймера, ділять зовнішньою мікросхемою.
'''))
nb.questions('вимірювання частоти', [
    ('Потрібно вимірювати 440 Гц з похибкою до 0,01 % за час не більше 0,1 с. Чи підійде метод воріт?', 'Ні: $1/(440\\cdot0{,}1)\\approx2{,}3$ %. Метод періоду на 170 МГц дасть $440/170\\cdot10^6\\approx2{,}6\\cdot10^{-4}$ % за один період 2,3 мс (за умови точного кварцу).'),
    ('Чому різниця `TIM2->CCR1 - first` правильна й після переповнення лічильника?', 'TIM2 32-бітний, як і `uint32_t`, а віднімання беззнакових чисел виконується за модулем $2^{32}$. Для 16-бітного таймера результат слід привести до `uint16_t`.'),
    ('Вимірювання однакове щоразу до останньої цифри, але відрізняється від еталонного частотоміра на 0,4 %. У чому річ?', 'Це похибка тактового генератора МК, найімовірніше HSI16. Повторюваність не означає точності; допоможе кварц або калібрування.')])

# ================================================================= 6
nb.md(r'''
---

# Енкодер, запуск інших модулів, частотна модуляція <a class="anchor" id="more"></a>

''' + nb.goals(['Декодувати квадратурний енкодер апаратно', 'Пояснювати, навіщо АЦП і ЦАП запускають від таймера', 'Формувати частотно-модульований сигнал без розриву фази']) + r'''
### ⚙️ Квадратурний енкодер <a class="anchor" id="demo-enc"></a>

Ручка-енкодер видає два прямокутні сигнали A і B, зсунуті на чверть періоду. Напрям обертання визначає те, який з них випереджає. У режимі енкодера (SMS = 3) таймер сам рахує **кожен** фронт обох сигналів: чотири кроки на один період, угору або вниз. Програма лише читає CNT.
''')
nb.c('enc', r'''
#include "stm32g4xx.h"
''' + AF + r'''
int main(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM3EN;
    (void)RCC->APB1ENR1;
    GPIOA->PUPDR = (GPIOA->PUPDR & ~(0xFU << 12)) | (0x5U << 12);     /* підтяжки: контакти замикають на землю */
    pin_af(GPIOA, 6, 2);                                              /* A = TIM3_CH1 */
    pin_af(GPIOA, 7, 2);                                              /* B = TIM3_CH2 */
    TIM3->ARR = 0xFFFF;
    TIM3->CCMR1 = (1U << TIM_CCMR1_CC1S_Pos) | (1U << TIM_CCMR1_CC2S_Pos)
                | (15U << TIM_CCMR1_IC1F_Pos) | (15U << TIM_CCMR1_IC2F_Pos);   /* найсильніший фільтр завад */
    TIM3->SMCR = 3U << TIM_SMCR_SMS_Pos;                              /* рахувати фронти A і B */
    TIM3->CR1 = TIM_CR1_CEN;
    while (1) { __WFI(); }
}
''')
nb.code(r'''
mcu = Board(fw['enc']); mcu.drive('PA6', 0).drive('PA7', 0); q = 0.25e-3; t = 1e-3; pts = []
seq = [('PA6', 1), ('PA7', 1), ('PA6', 0), ('PA7', 0)]                       # A випереджає B
for turns, s in ((5, seq), (3, [('PA7', 1), ('PA6', 1), ('PA7', 0), ('PA6', 0)])):      # потім B випереджає A
    for _ in range(turns):
        for p, v in s: mcu.drive(p, v, t); t += q
    t += 4*q
while mcu.t < t: mcu.run(us=50); c = mcu.reg('TIM3.CNT'); pts.append((mcu.t, c - 65536 if c > 32767 else c))
fig, ax = plt.subplots(2, 1, figsize=(10, 4.8), sharex=True, gridspec_kw=dict(height_ratios=[1, 1.1])); scope(mcu, ['PA6', 'PA7'], ax=ax[0], names={'PA6': 'A', 'PA7': 'B'}, title='5 періодів уперед, 3 назад'); ax[0].set_xlabel('')
ax[1].step([x*1e3 for x, _ in pts], [y for _, y in pts], where='post', color=RED); ax[1].set_ylabel('CNT'); ax[1].set_xlabel('Час, мс'); plt.tight_layout(); plt.show()
print(f'Найбільше значення {max(y for _, y in pts)} (очікувано 4·5 = 20), наприкінці {pts[-1][1]} (очікувано 20 − 4·3 = 8)')
''', hidden=False)
nb.md(r'''
Брязкіт контактів енкодера такому лічильнику майже не шкодить: якщо один сигнал «тремтить», а другий сталий, лічильник робить крок уперед і крок назад, і сума не змінюється.

### Таймер запускає АЦП і ЦАП

Майже кожен таймер (крім TIM16 і TIM17) має внутрішній вихід **TRGO**, під'єднаний до інших модулів. Поле MMS регістра CR2 визначає, яка подія на нього потрапляє: оновлення, збіг каналу тощо. За сигналом TIM6_TRGO АЦП починає перетворення, а ЦАП видає наступне значення — без переривань і без тремтіння.

Навіщо це потрібно? Якщо відліки сигналу частоти $f$ та амплітуди $A$ брати з розкидом моментів $\sigma_t$, виникає похибка з середньоквадратичним значенням $2\pi f A\,\sigma_t/\sqrt2$, а відношення сигнал/шум обмежене величиною $-20\lg(2\pi f\sigma_t)$. Для сигналу 10 кГц і розкиду програмного запуску 1 мкс це лише 24 дБ — гірше, ніж у 4-бітного АЦП. Апаратний запуск зменшує розкид до часток такту. Повністю ланцюжок «таймер → АЦП → DMA» зберемо в Лекції 12.

### Частотна модуляція таймером

Якщо змінювати ARR, змінюється частота вихідного сигналу. Двопозиційна частотна модуляція (2-FSK) передає біт 0 частотою $f_0$, а біт 1 — частотою $f_1$. Так працюють прості радіомодеми та передавання даних телефонною лінією. З попереднім завантаженням нова частота починається **точно на межі періоду**, без стрибка фази, тому спектр сигналу вужчий, ніж у разі перемикання двох незалежних генераторів.

### ⚙️ Двопозиційна частотна модуляція <a class="anchor" id="demo-fsk"></a>

TIM2 формує меандр на PA5, TIM6 кожну мілісекунду бере наступний біт: $f_0=9$ кГц, $f_1=11$ кГц, швидкість 1000 біт/с.
''')
nb.c('fsk', r'''
#include "course.h"
''' + AF + r'''
#define ARR_HZ(f) (170000000U / (f) - 1U)
static const uint8_t msg[] = { 0xB2, 0x5C };                      /* 1011 0010 0101 1100 */

static void tone(uint32_t arr)
{
    TIM2->ARR = arr;                                      /* обидва регістри буферизовані: */
    TIM2->CCR1 = (arr + 1U) / 2U;                         /* зміна — на межі періоду */
}

void TIM6_DAC_IRQHandler(void)
{
    static uint32_t n;
    TIM6->SR = 0;
    uint32_t bit = (msg[n / 8U] >> (7U - n % 8U)) & 1U;   /* старший біт — перший */
    tone(bit ? ARR_HZ(11000U) : ARR_HZ(9000U));
    if (++n == 8U * sizeof msg) n = 0;
}

int main(void)
{
    HAL_Init();
    clock_170mhz();
    HAL_SuspendTick();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_TIM6_CLK_ENABLE();
    pin_af(GPIOA, 5, 1);                                  /* PA5 = TIM2_CH1 */
    tone(ARR_HZ(9000U));
    TIM2->CCMR1 = (6U << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE;
    TIM2->CCER = TIM_CCER_CC1E;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    TIM6->PSC = 170 - 1;
    TIM6->ARR = 1000 - 1;                                 /* 1000 біт/с */
    TIM6->EGR = TIM_EGR_UG;
    TIM6->SR = 0;
    TIM6->DIER = TIM_DIER_UIE;
    NVIC_EnableIRQ(TIM6_DAC_IRQn);
    TIM6->CR1 = TIM_CR1_CEN;
    while (1) { __WFI(); }
}
''', 'hal')
nb.code(r'''
mcu = Board(fw['fsk']).run(ms=17.6); e = np.array(mcu.edges('PA5')); fi = 1/np.diff(e); tb = mcu.exceptions[0][0]; bits = '1011001001011100'
got = [np.median(fi[(e[:-1] > tb + (k + 0.2)*1e-3) & (e[1:] < tb + (k + 0.95)*1e-3)]) for k in range(16)]; rx = ''.join('1' if g > 10e3 else '0' for g in got)
fig, ax = plt.subplots(2, 1, figsize=(11, 5.4)); scope(mcu, ['PA5'], t0=tb + 0.6e-3, t1=tb + 1.8e-3, ax=ax[0], title='Перехід 1 → 0: фаза неперервна')
ax[0].axvline((tb + 1e-3)*1e3, color=RED, ls='--', lw=1.2); ax[0].text((tb + 1.008e-3)*1e3, ax[0].get_ylim()[1]*0.93, 'межа біта', color=RED, fontsize=10, va='top')
ax[1].step(e[:-1]*1e3, fi/1e3, where='post', color=BLUE); ax[1].set_ylim(8, 12.4); ax[1].set_xlabel('Час, мс'); ax[1].set_ylabel('f миттєва, кГц')
for k, x in enumerate(bits): ax[1].text((tb + (k + 0.5)*1e-3)*1e3, 11.7, x, ha='center', fontsize=12, color=RED)
plt.tight_layout(); plt.show()
compare([('f0', 9000, np.median(fi[fi < 10e3]), 'Гц'), ('f1', 11000, np.median(fi[fi > 10e3]), 'Гц')]); print('Передано ', bits); print('Прийнято ', rx, '— збіг' if rx == bits else '— ПОМИЛКА')
''', hidden=False)
nb.md(r'''
«Приймач» у цій комірці — той самий метод періоду: за проміжком між фронтами він визначає, котра з двох частот передається. На МК так само працює захоплення входу, а за наявності шуму надійніший алгоритм Герцеля (Лекція 13).
''')
nb.md(nb.box('mistake', 'дві функції на одному виводі', r'''
Альтернативні функції виводу взаємовиключні. PA5 може бути виходом TIM2_CH1, сигналом SCK модуля SPI1 або світлодіодом LD2, але не одночасно. Перед написанням програми складіть **таблицю виводів** усього пристрою; CubeMX показує конфлікти сам. Також пам'ятайте, що налаштований вивід — ще не все: каналу потрібні біт CCxE, а таймерам TIM1, TIM8, TIM15–17 — і MOE.
'''))
nb.questions('енкодер, запуск, модуляція', [
    ('Енкодер дає 20 періодів на оберт. Скільки одиниць CNT припадає на оберт у режимі SMS = 3?', '$20\\cdot4=80$: рахується кожен фронт обох сигналів.'),
    ('Чим поганий запуск АЦП з обробника переривання таймера?', 'Момент запуску залежить від затримки входу в обробник, інших переривань і критичних секцій. Розкид моментів відліку перетворюється на шум, тим більший, що вища частота сигналу.'),
    ('Чому в прикладі 2-FSK CCR1 змінюють разом з ARR?', 'Щоб зберегти заповнення 50 %. За сталого CCR1 імпульс мав би однакову тривалість для обох частот, і форма сигналу (рівень гармонік) залежала б від біта.')])

# ================================================================= задачі
nb.md('<a class="anchor" id="tasks"></a>')
nb.problems('таймери', [
    ('Для колекторного двигуна потрібна ШІМ 20 кГц від TIM3 на 170 МГц. Знайдіть PSC, ARR, роздільність у бітах і CCR для заповнення 35 %.',
     '$170\\cdot10^6/20\\,000=8500\\le65\\,536$, тому PSC = 0, ARR = 8499. Роздільність $\\log_2 8500\\approx13{,}1$ біта. $CCR=0{,}35\\cdot8500=2975$.'),
    ('Розрахуйте RC-фільтр для ШІМ 200 кГц, щоб пульсації не перевищували 10 мВ за $V_{DD}=3{,}3$ В. Яка частота зрізу? Скільки чекати, доки напруга встановиться з похибкою 1 %?',
     'Найгірший випадок $D=0{,}5$: $RC\\ge3{,}3\\cdot0{,}25\\cdot5\\cdot10^{-6}/0{,}01=412$ мкс. Беремо 4,7 кОм і 100 нФ: $RC=470$ мкс, пульсації 8,8 мВ. $f_c=1/(2\\pi\\cdot470\\cdot10^{-6})\\approx339$ Гц. Установлення до 1 %: $RC\\ln100\\approx2{,}2$ мс. Якщо це надто повільно, ставлять фільтр другого порядку.'),
    ('Прилад має вимірювати частоти 100 Гц…10 кГц із похибкою не більше 0,1 %, оновлюючи результат 10 разів за секунду. Оберіть метод і таймер.',
     'Метод воріт із $T_в=0{,}1$ с дає на 100 Гц $\\pm1/(100\\cdot0{,}1)=\\pm10$ % — не підходить. Метод періоду на 10 кГц: $\\pm10^4/170\\cdot10^6\\approx0{,}006$ % — підходить у всьому діапазоні. На 100 Гц період містить 1 700 000 тактів, більше за 65 536, тому потрібен 32-бітний **TIM2**. Генератор — кварц: похибка HSI16 до 1 % перевищує допуск.'),
    ('TIM1 керує півмостом на 50 кГц, 170 МГц. Транзистори потребують мертвого часу 200 нс. Знайдіть DTG та найбільше досяжне заповнення верхнього ключа, якщо нижній має відкриватися щонайменше на 500 нс кожного періоду.',
     '$DTG=200\\cdot10^{-9}\\cdot170\\cdot10^6=34$. Період 20 мкс. Нижній ключ разом із двома мертвими паузами займає $0{,}5+2\\cdot0{,}2=0{,}9$ мкс, отже верхній відкритий не довше ніж $19{,}1$ мкс: $D_{max}=95{,}5$ %.'),
    ('Програма має виміряти тривалість імпульсу далекоміра HC-SR04 (від 0,1 до 25 мс) з роздільністю відстані не гіршою за 1 мм. Швидкість звуку 343 м/с. Оберіть такт таймера та перевірте, чи вистачить 16 бітів.',
     'Звук проходить шлях туди й назад: 1 мм відстані — це $2\\cdot10^{-3}/343\\approx5{,}8$ мкс. Такту 1 мкс (PSC = 169) достатньо із запасом: крок 0,17 мм. Найдовший імпульс 25 мс = 25 000 тактів < 65 536, тож 16 бітів вистачить. Сигнал ECHO 5-вольтовий: вхід PA0 під\'єднують через дільник (Лекція 7).')])

cells = nb.cells[:4]                          # сусідні текстові комірки об'єднуємо
for c in nb.cells[4:]:
    if c.cell_type == cells[-1].cell_type == 'markdown' and len(cells) > 4: cells[-1].source += '\n\n' + c.source
    else: cells.append(c)
nb.cells = cells

nb.finish('таймери', r'''
- Частота оновлення $f=\dfrac{f_{TIM}}{(PSC+1)(ARR+1)}$. Найменший PSC дає найкращу роздільність, «круглий» такт — найзручніший код.
- **Попереднє завантаження** застосовує нові ARR і CCR лише на межі періоду; без нього лічильник може «проскочити» новий період.
- ШІМ: $D=CCR/(ARR+1)$, роздільність $\log_2(ARR+1)$ біт. Подвоєння частоти коштує одного біта.
- ШІМ із RC-фільтром — простий ЦАП з пульсаціями $V_{DD}D(1-D)T/(RC)$.
- TIM1 формує комплементарні виходи з **мертвим часом** $DTG/f_{TIM}$; для виходів потрібен біт MOE.
- **Захоплення** запам'ятовує момент фронту апаратно. Метод воріт має похибку $1/(fT_в)$, метод періоду — $f/f_{TIM}$; вони однакові на частоті $\sqrt{f_{TIM}/T_в}$.
- Таймер сам декодує енкодер, запускає АЦП і ЦАП без тремтіння та формує частотну модуляцію без розриву фази.
''', ['STMicroelectronics. AN4013: Introduction to timers for STM32 MCUs. Application note.',
      'STMicroelectronics. AN4776: How to use general-purpose timer peripheral on STM32 MCUs. Application note.'])
print(nb.save())

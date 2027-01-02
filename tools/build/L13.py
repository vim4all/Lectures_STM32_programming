import numpy as np
from nbgen import NB

def fir_design(taps, fc, fs):
    """Метод вікна: ідеальна імпульсна характеристика ФНЧ, помножена на вікно Геммінга."""
    n = np.arange(taps) - (taps - 1)/2
    h = 2*fc/fs*np.sinc(2*fc/fs*n)*np.hamming(taps)
    return h/h.sum()
H = fir_design(32, 1000, 16000)
def carr(x, fmt, per=6):
    x = [format(v, fmt) for v in x]; return ',\n    '.join(', '.join(x[i:i + per]) for i in range(0, len(x), per))
HF = carr([float(f'{v:.7f}') for v in H], '.7f').replace(',', 'f,') + 'f'
HQ = carr([int(round(v*32768)) for v in H], 'd', 8)

nb = NB('13')
nb.header(['Дискретні сигнали та аліасинг: чому 7 кГц не відрізнити від 1 кГц',
           'Нерекурсивні фільтри: ковзне середнє, метод вікна, згортка на мікроконтролері',
           'Рекурсивні фільтри: біквадратна ланка та її стійкість',
           'Числа з фіксованою комою Q15 і модуль FPU: такти та похибка',
           'Виявлення тонів: алгоритм Герцеля; швидке перетворення Фур\'є',
           'Співпроцесор CORDIC, квадратурна демодуляція АМ і ЧМ',
           'Оброблення блоками та бюджет реального часу'])
nb.toc([(0, 'Дискретні сигнали та аліасинг', 'discrete'),
        (1, '⚙️ Три частоти — один набір відліків', 'fw-alias'),
        (0, 'Нерекурсивні фільтри (FIR)', 'fir'),
        (1, '🔬 Проєктування фільтра методом вікна', 'demo-fir'),
        (1, '⚙️ Фільтр на мікроконтролері та звірка з NumPy', 'fw-fir'),
        (0, 'Рекурсивні фільтри (IIR)', 'iir'),
        (1, '🔬 Полюси, стійкість і характеристика', 'demo-iir'),
        (1, '⚙️ Біквадратна ланка', 'fw-iir'),
        (0, 'Фіксована кома Q15 проти FPU', 'q15'),
        (1, '⚙️ Переповнення та насичення', 'fw-sat'),
        (1, '⚙️ Такти й похибка', 'fw-q15'),
        (0, 'Виявлення тонів і спектр', 'spectrum'),
        (1, '⚙️ Декодер DTMF на алгоритмі Герцеля', 'fw-goertzel'),
        (1, '⚙️ Власне ШПФ проти NumPy', 'fw-fft'),
        (1, '🔬 Розтікання спектра та вікна', 'demo-leak'),
        (0, 'CORDIC і демодуляція радіосигналів', 'radio'),
        (1, '⚙️ CORDIC проти sinf()', 'fw-cordic'),
        (1, '⚙️ Приймач АМ і ЧМ', 'fw-rx'),
        (0, 'Бюджет реального часу', 'budget'),
        (0, 'Задачі', 'tasks'),
        (0, '📌 Підсумок лекції', 'summary'),
        (0, '📚 Рекомендована література', 'references')])
nb.setup(r'''
# ---------- допоміжні функції цієї лекції ----------
import tempfile
BLUE, RED, GREEN, ORANGE, VIOLET, GRAY = '#2563eb', '#dc2626', '#16a34a', '#f59e0b', '#7c3aed', '#64748b'
dB = lambda x: 20*np.log10(np.abs(x) + 1e-12)

def compare(rows, w=40, h=('формула', 'вимірян.')):
    """Таблиця «формула — вимірювання — відхилення»; рядок: (назва, формула, вимірювання, одиниця)."""
    print(f'{"Величина":<{w}}{h[0]:>11}{h[1]:>11}  {"":6}відхилення')
    for name, a, b, unit in rows: print(f'{name:<{w}}{a:>11.5g}{b:>11.5g}  {unit:<6}{(b/a - 1)*100:>+8.2f} %')

def freqz(b, a, f, fs):
    """Комплексна частотна характеристика фільтра з коефіцієнтами b, a на частотах f."""
    z = np.exp(-2j*np.pi*np.asarray(f)/fs); return np.polyval(b[::-1], z)/np.polyval(a[::-1], z)

def wire(d, *pts):
    for p, q in zip(pts, pts[1:]): d.add(elm.Line().endpoints(p, q))
def text(d, x, y, s, **kw): d.add(elm.Label().at((x, y)).label(s, **kw))
def box(d, x, y, w, h, s, fill='#eef2ff', fs=11):
    d.add(elm.Rect(corner1=(-w/2, -h/2), corner2=(w/2, h/2), fill=fill, theta=0).at((x, y))); d.add(elm.Label().at((x, y)).label(s, fontsize=fs, halign='center', valign='center'))
def circ(d, x, y, s, r=.38):
    """Коло суматора або помножувача; знак малюємо лініями, щоб він був точно в центрі."""
    d.add(elm.Dot(radius=r, open=True).at((x, y))); a, b = (.2, 0) if s == '+' else (.15, .15)
    for q in ((a, b), (b, -a)): d.add(elm.Line().endpoints((x - q[0], y - q[1]), (x + q[0], y + q[1])).zorder(9))
def arrow(d, p, q, **kw): return d.add(elm.Arrow(headwidth=.18, headlength=.28, **kw).endpoints(p, q))
''')

# ================================================================= 1
nb.md(r'''
---

# Дискретні сигнали та аліасинг <a class="anchor" id="discrete"></a>

''' + nb.goals(['Описувати сигнал послідовністю відліків і нормованою частотою',
                'Передбачати, на якій частоті з\'явиться складова понад $f_д/2$',
                'Проєктувати цифрові фільтри FIR та IIR і переносити їх на мікроконтролер',
                'Обирати між фіксованою та плаваючою комою за тактами й похибкою',
                'Виявляти тони, обчислювати спектр, демодулювати АМ і ЧМ',
                'Перевіряти, чи вкладається алгоритм у бюджет реального часу']) + nb.concepts([
    ('Дискретний сигнал $x[n]$', 'Послідовність чисел; номер $n$ відповідає моменту $nT_д$'),
    ('Нормована частота', '$F = f/f_д$, періодів на відлік; однозначно розрізняються лише $|F| \\le 0{,}5$'),
    ('Дзеркальна частота (alias)', 'Частота $|f - kf_д|$ у межах $0\\ldots f_д/2$, на якій «видно» складову $f$'),
    ('Імпульсна характеристика $h[n]$', 'Реакція фільтра на одиничний відлік $1, 0, 0, \\ldots$'),
    ('Реальний час', 'Гарантія, що оброблення кожного блока завершиться до приходу наступного')]) + r'''

У Лекції 12 ми побудували тракт «таймер → АЦП → DMA → буфер». Тепер працюватимемо з його вмістом: **цифрове оброблення сигналів** (digital signal processing, DSP) — це арифметика над масивами відліків. Його переваги — повторюваність (коефіцієнти не старіють і не залежать від температури), гнучкість (новий фільтр — це нова таблиця чисел) і вузькі смуги, недосяжні для RC-кіл. Плата — такти процесора.

Після дискретизації косинус частотою $f$ перетворюється на $x[n] = \cos(2\pi\frac{f}{f_д}n)$. Додамо до частоти $kf_д$:

$$\cos\!\left(2\pi\frac{f + kf_д}{f_д}n\right) = \cos\!\left(2\pi\frac{f}{f_д}n + 2\pi kn\right) = \cos\!\left(2\pi\frac{f}{f_д}n\right),$$

бо $kn$ — ціле. Отже, частоти $f$, $f_д - f$, $f_д + f, \ldots$ дають **ті самі числа**:

$$\boxed{\,f_{вид} = \left|f - f_д\cdot\mathrm{round}\!\left(\frac{f}{f_д}\right)\right|\,}$$

**Приклад.** $f_д = 8$ кГц. Тон 7 кГц виглядає як $|7-8| = 1$ кГц, 9 кГц — теж як 1 кГц, а 12,5 кГц — як $|12{,}5-16| = 3{,}5$ кГц.
''')
nb.md(r'''
### ⚙️ Три частоти — один набір відліків <a class="anchor" id="fw-alias"></a>

Щоб не повторювати в кожному прикладі код Лекції 12, винесемо введення сигналу в окремий файл `acq.h` і підключатимемо його директивою `#include`. У ньому дві функції: `capture()` записує в масив $n$ відліків із частотою таймера, `stream_start()` запускає безперервний потік через DMA. Макрос `CYCLES(код)` повертає тривалість фрагмента в тактах ядра.
''')
nb.code(r'''
LIB = tempfile.mkdtemp()
acq_h = r"""
/* acq.h - введення й виведення відліків: TIM6 -> АЦП1 (PA0) -> DMA; DMA -> ЦАП1 (PA4). Ядро 16 МГц. */
#include "stm32g4xx.h"
#include <math.h>

#define PI_F 3.14159265f
#define CYCLES(code) ({ uint32_t t0_ = DWT->CYCCNT; code; DWT->CYCCNT - t0_; })

static void delay_us(uint32_t us) { uint32_t t = DWT->CYCCNT; while (DWT->CYCCNT - t < us * 16U) { } }

static void acq_init(uint32_t fs)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    RCC->AHB1ENR |= RCC_AHB1ENR_DMA1EN | RCC_AHB1ENR_DMAMUX1EN | RCC_AHB1ENR_CORDICEN;
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_ADC12EN | RCC_AHB2ENR_DAC1EN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM6EN;
    (void)RCC->APB1ENR1;
    GPIOA->MODER |= GPIO_MODER_MODE0 | GPIO_MODER_MODE4;
    ADC12_COMMON->CCR = ADC_CCR_CKMODE_0;                       /* 16 МГц */
    ADC1->CR = 0;
    ADC1->CR = ADC_CR_ADVREGEN;
    delay_us(20);
    ADC1->CR |= ADC_CR_ADCAL;
    while (ADC1->CR & ADC_CR_ADCAL) { }
    delay_us(2);
    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    while (!(ADC1->ISR & ADC_ISR_ADRDY)) { }
    ADC1->SMPR1 = 3U << ADC_SMPR1_SMP1_Pos;                     /* 24,5 такту */
    ADC1->SQR1 = 1U << ADC_SQR1_SQ1_Pos;
    ADC1->CFGR |= (13U << ADC_CFGR_EXTSEL_Pos) | ADC_CFGR_EXTEN_0;   /* запуск від TIM6_TRGO */
    TIM6->ARR = SystemCoreClock / fs - 1U;
    TIM6->CR2 = TIM_CR2_MMS_1;
}

static inline void capture(volatile uint16_t *dst, uint32_t n)  /* n відліків поспіль */
{
    ADC1->CR |= ADC_CR_ADSTART;
    TIM6->CR1 = TIM_CR1_CEN;
    for (uint32_t i = 0; i < n; i++) {
        while (!(ADC1->ISR & ADC_ISR_EOC)) { }
        dst[i] = (uint16_t)ADC1->DR;
    }
    TIM6->CR1 = 0;
    ADC1->CR |= ADC_CR_ADSTP;
    while (ADC1->CR & ADC_CR_ADSTP) { }
}

static inline void stream_start(volatile uint16_t *in, volatile uint16_t *out, uint32_t n)
{
    DMAMUX1_Channel0->CCR = 5;                                  /* ADC1 -> DMA1, канал 1 */
    DMA1_Channel1->CPAR = (uint32_t)&ADC1->DR;
    DMA1_Channel1->CMAR = (uint32_t)in;
    DMA1_Channel1->CNDTR = n;
    DMA1_Channel1->CCR = DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_0 | DMA_CCR_MINC | DMA_CCR_CIRC | DMA_CCR_HTIE | DMA_CCR_TCIE;
    DMA1_Channel1->CCR |= DMA_CCR_EN;
    if (out) {
        DMAMUX1_Channel1->CCR = 6;                              /* DAC1_CH1 -> DMA1, канал 2 */
        DMA1_Channel2->CPAR = (uint32_t)&DAC1->DHR12R1;
        DMA1_Channel2->CMAR = (uint32_t)out;
        DMA1_Channel2->CNDTR = n;
        DMA1_Channel2->CCR = DMA_CCR_DIR | DMA_CCR_MSIZE_0 | DMA_CCR_PSIZE_1 | DMA_CCR_MINC | DMA_CCR_CIRC;
        DMA1_Channel2->CCR |= DMA_CCR_EN;
        DAC1->CR = DAC_CR_TEN1 | (7U << DAC_CR_TSEL1_Pos) | DAC_CR_DMAEN1;
        DAC1->CR |= DAC_CR_EN1;
    }
    NVIC_EnableIRQ(DMA1_Channel1_IRQn);
    ADC1->CFGR |= ADC_CFGR_DMAEN | ADC_CFGR_DMACFG;
    ADC1->CR |= ADC_CR_ADSTART;
    TIM6->CR1 = TIM_CR1_CEN;
}
"""
with open(f'{LIB}/acq.h', 'w', encoding='utf-8') as fh: fh.write(acq_h)
print('acq.h записано:', len(acq_h.splitlines()), noun(len(acq_h.splitlines()), 'рядок'))
''', hidden=False)
nb.c('alias', r'''
#include "acq.h"

#define N 64U
volatile uint16_t x[N];

int main(void)
{
    acq_init(8000);                   /* fд = 8 кГц */
    capture(x, N);
    while (1) __WFI();
}
''', '-I{LIB}')
nb.code(r'''
fs = 8000; res = {}; t1 = Board(fw['alias']).analog('PA0', 1.65).run(ms=1).samples[0][0]      # момент першої вибірки: від нього рахуємо фазу
for f, c in ((1000, BLUE), (7000, RED), (9000, GREEN)):
    m = Board(fw['alias']).analog('PA0', lambda t, f=f: 1.65 + math.cos(2*math.pi*f*(t - t1))).run(ms=9)
    res[f] = (np.array(m.var('x')), c)
fig, ax = plt.subplots(figsize=(11, 4)); t = np.linspace(0, 2, 2000)
for (f, (x, c)), lw in zip(res.items(), (3, 1, 1)): ax.plot(t, 1.65 + np.cos(2*np.pi*f*t/1e3), color=c, lw=lw, alpha=.45 if f == 1000 else .8, label=f'вхід {f/1e3:g} кГц')
n = np.arange(17); ax.plot(n/fs*1e3, res[1000][0][:17]*3.3/4096, 'ko', ms=7, label='відліки (для всіх трьох)'); ax.set_ylim(.5, 3.5); ax.set_xlabel('t, мс'); ax.set_ylabel('u, В'); ax.legend(loc='upper right', ncol=4, fontsize=9); ax.set_title('$f_д$ = 8 кГц'); plt.tight_layout(); plt.show()
for f in (7000, 9000): print(f'{f/1e3:g} кГц проти 1 кГц: найбільша різниця кодів у 64 відліках = {abs(res[f][0] - res[1000][0]).max()}')
S = np.abs(np.fft.rfft(res[7000][0] - res[7000][0].mean())); print(f'Спектр сигналу 7 кГц має максимум на {np.argmax(S)*fs/64:.0f} Гц; формула: {abs(7000 - fs*round(7000/fs))} Гц')
''')
nb.md(nb.box('practice', 'аліасинг як корисний прийом', r'''
Якщо сигнал займає вузьку смугу, наприклад 10,695–10,705 МГц на виході тракту проміжної частоти, його не обов'язково дискретизувати понад 21 МГц. Досить $f_д$, більшої за подвоєну **смугу**, а не найвищу частоту: копія спектра сама опиниться внизу. Це **субдискретизація** (bandpass sampling). Умови — смуговий фільтр перед АЦП, достатньо швидка вибірка-зберігання та дуже малий джитер (Лекція 12): він множиться на високу вхідну частоту.
'''))
nb.questions('дискретні сигнали', [
    ('$f_д = 10$ кГц. На якій частоті з\'явиться завада 26 кГц?', '$|26 - 10\\cdot3| = 4$ кГц ($26/10 = 2{,}6$, округлюємо до 3).'),
    ('Чому частоту $f_д/2$ уже не можна надійно виміряти?', 'На період припадає рівно два відліки. Якщо вони потрапили на нулі синусоїди, сигнал зникає взагалі: результат залежить від фази.'),
    ('Скільки відліків на період має тон 1 кГц за $f_д = 48$ кГц і якою є нормована частота?', '48 відліків, $F = 1/48 \\approx 0{,}0208$.')])

# ================================================================= 2
nb.md(r'''
---

# Нерекурсивні фільтри (FIR) <a class="anchor" id="fir"></a>

''' + nb.goals(['Обчислювати вихід фільтра за означенням згортки', 'Оцінювати потрібну кількість коефіцієнтів', 'Реалізовувати фільтр на C і доводити його правильність порівнянням з еталоном']) + nb.concepts([
    ('Фільтр зі скінченною імпульсною характеристикою (FIR, КІХ)', 'Вихід — зважена сума останніх $L$ входів; зворотного зв\'язку немає'),
    ('Згортка', '$y[n] = \\sum_{k=0}^{L-1}h[k]\\,x[n-k]$'),
    ('MAC', 'Операція «помножити й додати» (multiply-accumulate) — основа всіх алгоритмів DSP'),
    ('Лінійна фаза', 'Симетричні коефіцієнти затримують усі частоти однаково — на $(L-1)/2$ відліків, форма сигналу не спотворюється')]) + r'''

Найпростіший цифровий фільтр ви вже знаєте: **ковзне середнє** з $L$ останніх відліків. Усі коефіцієнти дорівнюють $1/L$, а амплітудна характеристика

$$|H(f)| = \left|\frac{\sin(\pi Lf/f_д)}{L\sin(\pi f/f_д)}\right|$$

має нулі на частотах $f_д/L, 2f_д/L, \ldots$ Наприклад, за $f_д = 1$ кГц і $L=20$ нуль припадає на 50 Гц — мережева завада зникає. Ковзне середнє можна рахувати без циклу: $S[n] = S[n-1] + x[n] - x[n-L]$ — дві операції за будь-якої довжини (але тільки в цілих числах: з `float` похибки округлення накопичуються).

Проте бічні пелюстки ковзного середнього високі (перша — лише −13 дБ). Щоб формувати характеристику свідомо, коефіцієнти роблять різними.
''')
nb.code(r'''
with schemdraw.Drawing(fontsize=12) as d:
    xs = [0, 3.4, 6.8, 11.2]; arrow(d, (-1.8, 0), (-0.02, 0)); text(d, -1.6, .3, 'x[n]')
    for i, x in enumerate(xs):
        d.add(elm.Dot().at((x, 0))); circ(d, x, -1.5, '×'); arrow(d, (x, 0), (x, -1.12)); lab = ['h[0]', 'h[1]', 'h[2]', 'h[L−1]'][i]; arrow(d, (x - 1.2, -1.5), (x - .38, -1.5)); text(d, x - 1.15, -1.25, lab, fontsize=11)
        if i < 2: box(d, (x + xs[i + 1])/2, 0, 1.3, .9, '$z^{-1}$', '#dbeafe', 13); wire(d, (x, 0), (x + 1.05, 0)); arrow(d, (x + 2.35, 0), (x + 3.38, 0))
        if i: circ(d, x, -3.2, '+'); arrow(d, (x, -1.88), (x, -2.82))
    wire(d, (6.8, 0), (8.1, 0)); text(d, 8.75, -.05, '…', fontsize=16); arrow(d, (9.4, 0), (11.18, 0)); wire(d, (0, -1.88), (0, -3.2)); arrow(d, (0, -3.2), (3.02, -3.2)); arrow(d, (3.78, -3.2), (6.42, -3.2)); wire(d, (7.18, -3.2), (8.2, -3.2)); text(d, 8.75, -3.25, '…', fontsize=16); arrow(d, (9.4, -3.2), (10.82, -3.2)); arrow(d, (11.58, -3.2), (13.2, -3.2)); text(d, 12.7, -2.9, 'y[n]')
''')
nb.md(r'''
*Структура нерекурсивного фільтра:* $z^{-1}$ — затримка на один відлік (у програмі — елемент масиву).

### Метод вікна

Ідеальний фільтр нижніх частот із зрізом $f_{зр}$ має нескінченну імпульсну характеристику $\frac{2f_{зр}}{f_д}\,\mathrm{sinc}(2f_{зр}n/f_д)$. Її обрізають до $L$ коефіцієнтів, а щоб обрізання не створило викидів, множать на плавне **вікно**. Для вікна Геммінга ослаблення в смузі затримання сягає близько 53 дБ, а ширина перехідної смуги

$$\Delta f \approx \frac{3{,}3f_д}{L} \quad\Rightarrow\quad L \approx \frac{3{,}3f_д}{\Delta f}.$$

**Приклад.** $f_д = 16$ кГц, корисний тон 500 Гц, завада 3 кГц. Зріз поставимо на 1 кГц, перехід від 0,2 до 1,85 кГц дозволяє $\Delta f = 1650$ Гц, тобто $L = 3{,}3\cdot16000/1650 = 32$ коефіцієнти.

### 🔬 Проєктування фільтра методом вікна <a class="anchor" id="demo-fir"></a>
''')
nb.code(r'''
def fir_design(taps, fc, fs, win=np.hamming):
    n = np.arange(taps) - (taps - 1)/2; h = 2*fc/fs*np.sinc(2*fc/fs*n)*win(taps); return h/h.sum()

WIN = {'прямокутне': np.ones, 'Ганна': np.hanning, 'Геммінга': np.hamming, 'Блекмана': np.blackman}
def show_fir(L=32, fc=1.0, win='Геммінга'):
    fs = 16.0; h = fir_design(L, fc, fs, WIN[win]); f = np.linspace(0, fs/2, 2000); fig, ax = plt.subplots(1, 2, figsize=(13, 4), gridspec_kw=dict(width_ratios=[1, 1.7]))
    ax[0].stem(np.arange(L), h, linefmt=BLUE, markerfmt='o', basefmt=' '); ax[0].set_xlabel('k'); ax[0].set_title(f'Коефіцієнти h[k], L = {L}'); [l.set_markersize(4) for l in ax[0].get_lines()]
    ax[1].plot(f, dB(freqz(h, [1], f, fs)), color=RED, label=f'вікно {win}'); ax[1].plot(f, dB(freqz(np.ones(L)/L, [1], f, fs)), color=GRAY, lw=1, ls='--', label='ковзне середнє'); ax[1].axvline(fc, color=GREEN, ls=':', label='$f_{зр}$'); ax[1].set_ylim(-100, 14)
    ax[1].set_xlabel('f, кГц'); ax[1].set_ylabel('|H|, дБ'); ax[1].legend(loc='upper right', ncol=3, fontsize=9); ax[1].set_title(f'Затримка {(L - 1)/2/fs:.2f} мс; на 3 кГц: {dB(freqz(h, [1], [3.0], fs))[0]:.0f} дБ'); plt.tight_layout(); plt.show()
interact(show_fir, L=widgets.IntSlider(value=32, min=4, max=128, step=4, description='L', continuous_update=False), fc=widgets.FloatSlider(value=1, min=.2, max=6, step=.1, description='f_зр, кГц', continuous_update=False), win=widgets.Dropdown(options=list(WIN), value='Геммінга', description='вікно'));
''')
nb.md(r'''
### ⚙️ Фільтр на мікроконтролері та звірка з NumPy <a class="anchor" id="fw-fir"></a>

Коефіцієнти розраховуємо в Python і вставляємо в програму на C як таблицю `const` — вона потрапить у Flash. Прошивка оцифровує суміш 500 Гц і 3 кГц, фільтрує її та зберігає обидва масиви. Ми заберемо їх з пам'яті МК і порахуємо ту саму згортку в NumPy з подвійною точністю.
''')
nb.code(r'''
h = fir_design(32, 1000, 16000)
print('static const float h[32] = {'); [print('    ' + ', '.join(f'{v:.7f}f' for v in h[i:i + 6]) + ',') for i in range(0, 32, 6)]; print('};')
''', hidden=False)
nb.c('fir', r'''
#include "acq.h"

#define N 256U
#define L 32U
static const float h[L] = {           /* ФНЧ 1 кГц, fд = 16 кГц, вікно Геммінга */
    ''' + HF + r'''
};
volatile uint16_t raw[N];
float x[N], y[N];
volatile uint32_t cyc;

static float fir_step(float in)       /* один відлік: кільцева лінія затримки */
{
    static float line[L];
    static uint32_t pos;
    float acc = 0.0f;
    uint32_t k = pos;
    line[pos] = in;
    for (uint32_t i = 0; i < L; i++) {
        acc += h[i] * line[k];
        k = k ? k - 1U : L - 1U;
    }
    pos = (pos + 1U) % L;
    return acc;
}

int main(void)
{
    acq_init(16000);
    capture(raw, N);
    for (uint32_t i = 0; i < N; i++) x[i] = ((float)raw[i] - 2048.0f) / 2048.0f;
    cyc = CYCLES(for (uint32_t i = 0; i < N; i++) y[i] = fir_step(x[i]));
    while (1) __WFI();
}
''', '-I{LIB} -O2')
nb.code(r'''
u = lambda t: 1.65 + 0.8*math.sin(2*math.pi*500*t) + 0.5*math.sin(2*math.pi*3000*t)
mcu = Board(fw['fir']).analog('PA0', u).run(ms=25)
x = (np.array(mcu.var('raw'), float) - 2048)/2048; y = np.array(mcu.var('y')); ref = np.convolve(x, h)[:256]
fig, ax = plt.subplots(1, 2, figsize=(13, 3.9), gridspec_kw=dict(width_ratios=[2, 1])); t = np.arange(256)/16
ax[0].plot(t, x, color=GRAY, lw=1, label='вхід x'); ax[0].plot(t, y, color=RED, label='вихід y (МК)'); ax[0].plot(t[::4], ref[::4], '.', color='k', label='NumPy'); ax[0].set_ylim(-1, 1.35); ax[0].legend(loc='upper right', ncol=3, fontsize=9); ax[0].set_xlabel('t, мс')
ax[1].plot(t, (y - ref)*1e6, color=VIOLET, lw=1); ax[1].set_title('Різниця МК − NumPy, ×10⁻⁶'); ax[1].set_xlabel('t, мс'); plt.tight_layout(); plt.show()
amp = lambda s, f: 2*abs(np.mean(s*np.exp(-2j*np.pi*f*np.arange(len(s))/16000)))                  # амплітуда складової
s = slice(32 + 0, 32 + 192)                                                                        # після перехідного процесу, ціле число періодів
compare([('підсилення на 500 Гц', abs(freqz(h, [1], [500], 16000)[0]), amp(y[s], 500)/amp(x[s], 500), ''), ('підсилення на 3 кГц', abs(freqz(h, [1], [3000], 16000)[0]), amp(y[s], 3000)/amp(x[s], 3000), '')])
print(f'Найбільша різниця з NumPy: {abs(y - ref).max():.1e} (точність float — близько 6e-8 відносно одиниці)'); print(f"Тривалість: {mcu.var('cyc')/256:.0f} {noun(mcu.var('cyc')/256, 'такт')} на відлік, {mcu.var('cyc')/256/32:.1f} такту на коефіцієнт")
''')
nb.md(r'''
Прошивка й NumPy збігаються до останніх розрядів `float`. Такий прийом — **звірка з еталонною моделлю відлік за відліком** — головний спосіб довести правильність DSP-коду. «Звучить правильно» не доказ: переплутаний на одиницю індекс або обернений порядок коефіцієнтів на слух непомітний.
''')
nb.md(nb.box('mistake', 'перші L відліків', r'''
Лінія затримки на старті заповнена нулями, тому перші $L-1$ виходів — **перехідний процес**, а не профільтрований сигнал. Так само помиляються, коли обробляють кожен блок DMA незалежно, починаючи з нульової лінії: на межах блоків з'являються періодичні клацання. Стан фільтра має зберігатися між викликами (у прикладі — `static`).
'''))
nb.questions('нерекурсивні фільтри', [
    ('Ковзне середнє з 16 відліків за $f_д = 8$ кГц. На яких частотах нулі?', '500, 1000, 1500 Гц і далі через 500 Гц до 4 кГц.'),
    ('Скільки MAC-операцій за секунду потребує фільтр з 64 коефіцієнтів за $f_д = 48$ кГц?', '$64\\cdot48000 = 3{,}07$ млн.'),
    ('У скільки разів зросте довжина фільтра, якщо звузити перехідну смугу вчетверо?', 'Учетверо: $L \\propto f_д/\\Delta f$.'),
    ('Чому FIR-фільтр завжди стійкий?', 'Зворотного зв\'язку немає: вихід — скінченна сума обмежених доданків.')])

# ================================================================= 3
nb.md(r'''
---

# Рекурсивні фільтри (IIR) <a class="anchor" id="iir"></a>

''' + nb.goals(['Обчислювати коефіцієнти біквадратної ланки за частотою зрізу та добротністю', 'Перевіряти стійкість за полюсами', 'Реалізовувати ланку в транспонованій прямій формі II']) + nb.concepts([
    ('Фільтр з нескінченною імпульсною характеристикою (IIR, НІХ)', 'Вихід залежить і від попередніх виходів, тому реакція теоретично не закінчується'),
    ('Біквадратна ланка (biquad)', 'Фільтр другого порядку з п\'ятьма коефіцієнтами $b_0, b_1, b_2, a_1, a_2$'),
    ('Полюси', 'Корені $z^2 + a_1z + a_2 = 0$; фільтр стійкий, коли $|z_i| < 1$'),
    ('Добротність $Q$', 'Визначає підйом поблизу зрізу; $Q = 0{,}707$ — характеристика Баттерворта')]) + r'''

FIR-фільтр з вузькою смугою потребує сотень коефіцієнтів. Зворотний зв'язок дозволяє обійтися кількома, як контур з добротністю замінює довгу лінію затримки. Різницеве рівняння біквадратної ланки

$$y[n] = b_0x[n] + b_1x[n-1] + b_2x[n-2] - a_1y[n-1] - a_2y[n-2].$$

Коефіцієнти ФНЧ за частотою зрізу $f_{зр}$ і добротністю $Q$ (білінійне перетворення аналогового прототипу):

$$w = 2\pi\frac{f_{зр}}{f_д},\quad \alpha = \frac{\sin w}{2Q},\quad b_0 = b_2 = \frac{1-\cos w}{2(1+\alpha)},\quad b_1 = 2b_0,\quad a_1 = \frac{-2\cos w}{1+\alpha},\quad a_2 = \frac{1-\alpha}{1+\alpha}.$$

У програмі вигідна **транспонована пряма форма II**: лише дві комірки стану і хороша точність з плаваючою комою:

$$y = b_0x + s_1,\qquad s_1 = b_1x - a_1y + s_2,\qquad s_2 = b_2x - a_2y .$$

Фільтри вищих порядків складають з кількох ланок, а не з одного довгого рівняння: корені многочлена високого степеня надто чутливі до округлення коефіцієнтів.

**Приклад.** $f_д = 16$ кГц, $f_{зр} = 1$ кГц, $Q = 0{,}707$: $w = 0{,}3927$, $\alpha = 0{,}2706$, $b_0 = 0{,}0300$, $a_1 = -1{,}4542$, $a_2 = 0{,}5741$. Модуль полюсів $\sqrt{a_2} = 0{,}758 < 1$ — фільтр стійкий.
''')
nb.md(r'''
### 🔬 Полюси, стійкість і характеристика <a class="anchor" id="demo-iir"></a>

Зменшуйте $f_{зр}$ та збільшуйте $Q$: полюси наближаються до одиничного кола, «дзвін» триває довше. Параметр «округлення» показує, що станеться, коли коефіцієнти зберегти з малою кількістю двійкових розрядів після коми.
''')
nb.code(r'''
def lowpass(fc, fs, Q=.7071):
    w = 2*np.pi*fc/fs; al = np.sin(w)/2/Q; b0 = (1 - np.cos(w))/2/(1 + al); return np.array([b0, 2*b0, b0]), np.array([1, -2*np.cos(w)/(1 + al), (1 - al)/(1 + al)])
def biquad(b, a, x):
    s1 = s2 = 0.0; y = np.empty(len(x))
    for i, v in enumerate(x): y[i] = b[0]*v + s1; s1 = b[1]*v - a[1]*y[i] + s2; s2 = b[2]*v - a[2]*y[i]
    return y
def show_iir(fc=1000, Q=.7071, bits=23):
    fs = 16000; b, a = lowpass(fc, fs, Q); a = np.round(a*2**bits)/2**bits; p = np.roots(a); imp = np.zeros(200); imp[0] = 1; y = biquad(b, a, imp); f = np.logspace(1, np.log10(7900), 500)
    fig, ax = plt.subplots(1, 3, figsize=(14, 4)); th = np.linspace(0, 2*np.pi, 200); ax[0].plot(np.cos(th), np.sin(th), color=GRAY, lw=1); ax[0].plot(p.real, p.imag, 'x', color=RED, ms=12, mew=3); ax[0].set_aspect('equal'); ax[0].set_title(f'Полюси, |z| = {abs(p).max():.4f}'); ax[0].set_xlim(-1.2, 1.2)
    ok = abs(p).max() < 1 - 1e-9; ax[1].semilogx(f, dB(freqz(b, a, f, fs)), color=BLUE); ax[1].set_ylim(-80, 30); ax[1].set_xlabel('f, Гц'); ax[1].set_ylabel('|H|, дБ'); ax[1].set_title('Стійкий' if ok else 'НЕСТІЙКИЙ', color=GREEN if ok else RED)
    ax[2].plot(np.arange(200)/fs*1e3, y, color=VIOLET); ax[2].set_xlabel('t, мс'); ax[2].set_title('Імпульсна характеристика'); plt.tight_layout(); plt.show()
interact(show_iir, fc=widgets.SelectionSlider(options=[20, 50, 100, 300, 1000, 3000], value=1000, description='f_зр, Гц', continuous_update=False), Q=widgets.SelectionSlider(options=[.5, .7071, 2, 10, 50], value=.7071, description='Q', continuous_update=False), bits=widgets.SelectionSlider(options=[6, 8, 10, 14, 23], value=23, description='округлення', continuous_update=False));
''')
nb.md(r'''
### ⚙️ Біквадратна ланка <a class="anchor" id="fw-iir"></a>

Коефіцієнти обчислює сама прошивка (це дозволяє змінювати частоту зрізу командою). Дві однакові ланки поспіль дають четвертий порядок. Для порівняння вимірюємо такти на відлік.
''')
nb.c('biquad', r'''
#include "acq.h"

#define N 256U
typedef struct { float b0, b1, b2, a1, a2, s1, s2; } biquad_t;
volatile uint16_t raw[N];
float x[N], y[N], coef[5];
volatile uint32_t cyc;

static void biquad_lowpass(biquad_t *f, float fc, float fs, float q)
{
    float w = 2.0f * PI_F * fc / fs, alpha = sinf(w) / (2.0f * q), k = 1.0f / (1.0f + alpha);
    f->b0 = f->b2 = 0.5f * (1.0f - cosf(w)) * k;
    f->b1 = 2.0f * f->b0;
    f->a1 = -2.0f * cosf(w) * k;
    f->a2 = (1.0f - alpha) * k;
    f->s1 = f->s2 = 0.0f;
}

static inline float biquad_step(biquad_t *f, float in)
{
    float out = f->b0 * in + f->s1;
    f->s1 = f->b1 * in - f->a1 * out + f->s2;
    f->s2 = f->b2 * in - f->a2 * out;
    return out;
}

int main(void)
{
    biquad_t s1, s2;
    acq_init(16000);
    biquad_lowpass(&s1, 1000.0f, 16000.0f, 0.7071f);
    s2 = s1;
    coef[0] = s1.b0; coef[1] = s1.b1; coef[2] = s1.b2; coef[3] = s1.a1; coef[4] = s1.a2;
    capture(raw, N);
    for (uint32_t i = 0; i < N; i++) x[i] = ((float)raw[i] - 2048.0f) / 2048.0f;
    cyc = CYCLES(for (uint32_t i = 0; i < N; i++) y[i] = biquad_step(&s2, biquad_step(&s1, x[i])));
    while (1) __WFI();
}
''', '-I{LIB} -O2')
nb.code(r'''
m2 = Board(fw['biquad']).analog('PA0', u).run(ms=25); b, a = lowpass(1000, 16000)
x = (np.array(m2.var('raw'), float) - 2048)/2048; y = np.array(m2.var('y')); ref = biquad(b, a, biquad(b, a, x)); c = m2.var('coef')
print('Коефіцієнти МК:   ', ' '.join(f'{v:.7f}' for v in c)); print('Коефіцієнти NumPy:', ' '.join(f'{v:.7f}' for v in [*b, *a[1:]]))
H2 = lambda f: abs(freqz(b, a, [f], 16000)[0])**2
s = slice(64, 256); compare([('підсилення на 500 Гц', H2(500), amp(y[s], 500)/amp(x[s], 500), ''), ('підсилення на 3 кГц', H2(3000), amp(y[s], 3000)/amp(x[s], 3000), '')])
print(f'Найбільша різниця з NumPy: {abs(y - ref).max():.1e}')
print(f"Дві ланки: {m2.var('cyc')/256:.0f} {noun(m2.var('cyc')/256, 'такт')} на відлік; FIR з 32 коефіцієнтів — {mcu.var('cyc')/256:.0f}")
''')
nb.md(r'''
| | FIR | IIR |
|---|---|---|
| Стійкість | завжди | треба перевіряти полюси |
| Фаза | лінійна (симетричні $h$) | нелінійна, затримка залежить від частоти |
| Операцій на відлік | багато: $L$ | мало: 5 на ланку |
| Чутливість до округлення | мала | велика за низьких $f_{зр}/f_д$ |
| Де застосовують | модеми, проріджування, вимірювання | аудіо, датчики, контури керування |
''')
nb.questions('рекурсивні фільтри', [
    ('Ланка має $a_1 = -1{,}9$, $a_2 = 1{,}02$. Чи стійка вона?', 'Ні: добуток комплексних спряжених полюсів дорівнює $a_2 = 1{,}02$, отже $|z| = 1{,}01 > 1$ — вихід наростатиме.'),
    ('Чому фільтр 8-го порядку реалізують чотирма ланками, а не одним рівнянням?', 'Положення восьми коренів дуже чутливе до округлення коефіцієнтів; у ланках кожна пара полюсів визначається власними двома коефіцієнтами.'),
    ('Прошивка читає ЕКГ, важлива форма імпульсу. Який тип фільтра доречніший?', 'FIR із симетричними коефіцієнтами: лінійна фаза не спотворює форму.')])

# ================================================================= 4
nb.md(r'''
---

# Фіксована кома Q15 проти FPU <a class="anchor" id="q15"></a>

''' + nb.goals(['Подавати дробові числа у форматі Q15', 'Запобігати переповненню насиченням', 'Обґрунтовувати вибір арифметики вимірюванням тактів і похибки']) + nb.concepts([
    ('Q15', '16-розрядне ціле зі знаком, що означає $X/2^{15}$; діапазон $[-1;\\ 1-2^{-15}]$ (Лекція 3)'),
    ('Насичення (saturation)', 'Обмеження результату крайнім значенням замість «перескакування» через переповнення'),
    ('SIMD', 'Одна інструкція обробляє два 16-розрядні числа, упаковані в 32-розрядний регістр'),
    ('FPU', 'Апаратний модуль чисел `float` ядра Cortex-M4F')]) + r'''

Добуток двох чисел Q15 має формат Q30, тому після накопичення його зсувають: $y = \left(\sum h_kx_k\right) \gg 15$. Проміжну суму тримають у 64- або 32-розрядному накопичувачі, а в кінці перевіряють, чи вміщується результат.

### ⚙️ Переповнення та насичення <a class="anchor" id="fw-sat"></a>

Складемо два сигнали по 0,7 шкали. Сума 1,4 у Q15 не вміщується. Подивіться, що зробить звичайне перетворення до `int16_t` і що — інструкція насичення `SSAT`.
''')
nb.c('sat', r'''
#include "stm32g4xx.h"
#include <math.h>

#define N 128U
int16_t wrap[N], sat[N];

int main(void)
{
    for (uint32_t i = 0; i < N; i++) {
        int32_t a = (int32_t)(0.7f * 32768.0f * sinf(6.2831853f * 2.0f * (float)i / (float)N));
        int32_t b = a;
        wrap[i] = (int16_t)(a + b);                        /* старші розряди відкинуто */
        sat[i] = (int16_t)__SSAT(a + b, 16);               /* обмежено до -32768 … 32767 */
    }
    while (1) __WFI();
}
''')
nb.code(r'''
m = Board(fw['sat']).run(ms=15); n = np.arange(128); true = 1.4*np.sin(2*np.pi*2*n/128)
fig, ax = plt.subplots(figsize=(10, 3.7)); ax.plot(n, true, color=GRAY, ls='--', label='точна сума'); ax.step(n, np.array(m.var('wrap'))/32768, color=RED, where='mid', lw=1.4, label='(int16_t) — переповнення'); ax.step(n, np.array(m.var('sat'))/32768, color=GREEN, where='mid', label='SSAT — насичення')
ax.set_ylim(-1.55, 2.1); ax.set_xlabel('n'); ax.set_ylabel('значення Q15'); ax.legend(loc='upper right', ncol=3, fontsize=9); plt.tight_layout(); plt.show()
rms = lambda v: np.sqrt(np.mean(v**2)); print(f"Діюча похибка: переповнення {rms(np.array(m.var('wrap'))/32768 - true):.2f}, насичення {rms(np.array(m.var('sat'))/32768 - true):.2f}")
''')
nb.md(r'''
Переповнення перетворює пік синусоїди на стрибок через усю шкалу. У звуці це гучний тріск, у контурі керування — аварія. Насичення теж спотворює сигнал, але так, як підсилювач, що дійшов до напруги живлення. Краще ж масштабувати сигнал із запасом, щоб до насичення не доходило.
''')
nb.md(r'''
### ⚙️ Такти й похибка <a class="anchor" id="fw-q15"></a>

Той самий фільтр з 32 коефіцієнтів виконаємо чотирма способами: `float` на FPU, `float` **без** FPU (програмна емуляція, як на Cortex-M0/M3), Q15 звичайним циклом і Q15 з інструкцією `SMLALD`, що за один раз виконує дві операції MAC. Для програмної емуляції збираємо окрему одиницю коду з викликами `__aeabi_fmul` і `__aeabi_fadd`: саме так компілятор множить і додає `float` на ядрі без FPU.
''')
nb.c('q15', r'''
#include "acq.h"

#define N 256U
#define L 32U
static const float h[L] = {
    ''' + HF + r'''
};
static const int16_t hq[L] = {        /* round(h * 32768) */
    ''' + HQ + r'''
};
float __aeabi_fmul(float, float) __attribute__((pcs("aapcs")));    /* бібліотека libgcc */
float __aeabi_fadd(float, float) __attribute__((pcs("aapcs")));

volatile uint16_t raw[N];
float x[N], y_fpu[N], y_soft[N];
int16_t xq[N], y_q15[N], y_simd[N];
volatile uint32_t c_fpu, c_soft, c_q15, c_simd;

/* h симетричні, тому h[k]*x[n-k] можна рахувати, рухаючись обома масивами вперед */
static __attribute__((noinline)) void fir_fpu(void)
{
    for (uint32_t n = L - 1U; n < N; n++) {
        const float *p = &x[n - (L - 1U)];
        float acc = 0.0f;
        for (uint32_t k = 0; k < L; k++) acc += h[k] * p[k];
        y_fpu[n] = acc;
    }
}

static __attribute__((noinline)) void fir_soft(void)
{
    for (uint32_t n = L - 1U; n < N; n++) {
        const float *p = &x[n - (L - 1U)];
        float acc = 0.0f;
        for (uint32_t k = 0; k < L; k++) acc = __aeabi_fadd(acc, __aeabi_fmul(h[k], p[k]));
        y_soft[n] = acc;
    }
}

static __attribute__((noinline)) void fir_q15(void)
{
    for (uint32_t n = L - 1U; n < N; n++) {
        const int16_t *p = &xq[n - (L - 1U)];
        int32_t acc = 1 << 14;                             /* 0,5 молодшого розряду: округлення */
        for (uint32_t k = 0; k < L; k++) acc += hq[k] * p[k];
        y_q15[n] = (int16_t)__SSAT(acc >> 15, 16);
    }
}

static __attribute__((noinline)) void fir_simd(void)
{
    for (uint32_t n = L - 1U; n < N; n++) {
        const int16_t *p = &xq[n - (L - 1U)], *c = hq;
        int64_t acc = 1 << 14;
        for (uint32_t k = 0; k < L / 2U; k++, p += 2, c += 2)
            acc = (int64_t)__SMLALD(__UNALIGNED_UINT32_READ(p), __UNALIGNED_UINT32_READ(c), (uint64_t)acc);
        y_simd[n] = (int16_t)__SSAT((int32_t)(acc >> 15), 16);
    }
}

int main(void)
{
    acq_init(16000);
    capture(raw, N);
    for (uint32_t i = 0; i < N; i++) {
        xq[i] = (int16_t)((raw[i] - 2048) * 16);           /* 12 розрядів -> Q15 */
        x[i] = (float)xq[i] / 32768.0f;
    }
    c_fpu = CYCLES(fir_fpu());
    c_soft = CYCLES(fir_soft());
    c_q15 = CYCLES(fir_q15());
    c_simd = CYCLES(fir_simd());
    while (1) __WFI();
}
''', '-I{LIB} -O2')
nb.code(r'''
m = Board(fw['q15']).analog('PA0', u).run(ms=130); x = (np.array(m.var('raw'), float) - 2048)/2048; ref = np.convolve(x, h)[:256][31:]; nn = 256 - 31
rows = [('float, FPU', 'y_fpu', 'c_fpu', 1), ('float, без FPU', 'y_soft', 'c_soft', 1), ('Q15, цикл на C', 'y_q15', 'c_q15', 32768), ('Q15, SMLALD', 'y_simd', 'c_simd', 32768)]
print(f"{'Спосіб':<18}{'тактів/відлік':>14}{'тактів/коеф.':>14}{'похибка (діюча)':>18}{'SNR, дБ':>9}"); cyc_, snr_ = [], []
for name, yv, cv, sc in rows:
    e = np.array(m.var(yv))[31:]/sc - ref; c = m.var(cv)/nn; sn = -dB(rms(e)/rms(ref)); cyc_.append(c); snr_.append(sn); print(f'{name:<18}{c:>14.0f}{c/32:>14.1f}{rms(e):>18.1e}{sn:>9.0f}')
print(f'\nТеоретична похибка округлення результату до Q15: 2^-15/√12 = {2**-15/12**.5:.1e}')
fig, ax = plt.subplots(1, 2, figsize=(13, 3.2)); y_ = range(4); lab = [r[0] for r in rows]
for a_, v, c, tt in ((ax[0], cyc_, BLUE, 'Тактів на відлік (менше — краще)'), (ax[1], snr_, GREEN, 'Відношення сигнал/похибка, дБ (більше — краще)')): a_.barh(y_, v, color=c, alpha=.8); a_.set_yticks(y_, lab); a_.invert_yaxis(); a_.set_title(tt, fontsize=11); a_.set_xlim(0, max(v)*1.15); [a_.text(q*1.01, i, f'{q:.0f}', va='center') for i, q in enumerate(v)]
plt.tight_layout(); plt.show()
''')
nb.md(r'''
Висновки, які варто запам'ятати:

- **Похибка.** Q15 обмежена округленням результату та коефіцієнтів до 16 розрядів. Для 12-розрядного АЦП цього досить: його власний шум більший. `float` має 24 розряди мантиси, тому додає мізерну похибку й не потребує масштабування.
- **Швидкість.** На Cortex-M4F Q15 із SIMD зазвичай найшвидша, звичайний `float` на FPU — у межах кількох разів від неї, а програмна емуляція `float` повільніша на порядок.
- **Вибір.** На МК з FPU пишіть у `float`, доки вистачає тактів: код простіший і безпечніший. Q15 потрібна на ядрах без FPU, для великих масивів (удвічі менше пам'яті) і там, де критичний кожен такт.

Кількість тактів — оцінка моделі без затримок Flash; співвідношення між способами на платі збережеться приблизно, а точні числа вимірюють там тим самим лічильником DWT.
''')
nb.md(nb.box('mistake', 'непомітний double', r'''
FPU ядра Cortex-M4F підтримує лише одинарну точність. Константа без суфікса `f` має тип `double`, і вираз `x * 0.1` змушує компілятор перейти до подвійної точності й викликати програмні функції `__aeabi_f2d` та `__aeabi_dmul`. Пишіть `0.1f`, `sinf()`, `sqrtf()`, а прапорці `-Wdouble-promotion` і `-Wfloat-conversion` допоможуть знайти пропущене (Лекція 4).
'''))
nb.code(r'''
code = 'float scale(float x) { return x * 0.1; }'
print(cc(code, 'asm', '-O2', '-Wdouble-promotion')); print('\n--- з суфіксом f ---'); print(cc(code.replace('0.1', '0.1f'), 'asm', '-O2'))
''')
nb.questions('арифметика', [
    ('Запишіть 0,3 у форматі Q15.', '$\\mathrm{round}(0{,}3\\cdot32768) = 9830$; похибка подання $1{,}2\\cdot10^{-5}$.'),
    ('Чому накопичувач 32 розряди не переповнюється у фільтрі з $\\sum|h_k| \\le 1$?', 'Сума не перевищує $2^{15}\\cdot2^{15} = 2^{30}$, що вміщується в `int32_t`. Якщо ж сума модулів більша за 2, потрібен 64-розрядний накопичувач або менший масштаб.'),
    ('Обробник переривання та головний цикл обидва використовують FPU. Чи зіпсують вони регістри одне одному?', 'Ні: ядро саме резервує місце й за потреби зберігає регістри S0–S15 (lazy stacking), а S16–S31 зберігає код функції. Але вхід у переривання може тривати довше.')])

# ================================================================= 5
nb.md(r'''
---

# Виявлення тонів і спектр <a class="anchor" id="spectrum"></a>

''' + nb.goals(['Обирати між алгоритмом Герцеля та ШПФ', 'Обчислювати роздільну здатність за частотою', 'Застосовувати вікно для зменшення розтікання спектра']) + nb.concepts([
    ('ДПФ (DFT)', '$X[k] = \\sum_{n=0}^{N-1}x[n]e^{-j2\\pi kn/N}$ — кореляція сигналу з $N$ комплексними експонентами'),
    ('Роздільна здатність', '$\\Delta f = f_д/N = 1/T_{спост}$: щоб розрізнити близькі тони, спостерігають довше'),
    ('Алгоритм Герцеля', 'Обчислення одного відліку ДПФ рекурсивним фільтром другого порядку'),
    ('ШПФ (FFT)', 'Швидкий алгоритм для всіх $N$ відліків ДПФ: $\\frac N2\\log_2N$ «метеликів» замість $N^2$ множень'),
    ('Розтікання спектра (leakage)', 'Поява сусідніх складових, коли в буфері не ціле число періодів')]) + r'''

Часто не потрібен увесь спектр, а лише відповідь «чи є тон $f_0$?»: телефонний набір DTMF, пілот-тон, частотна маніпуляція. Алгоритм Герцеля обчислює квадрат амплітуди на одній частоті з **одним** множенням на відлік:

$$s_n = x_n + c\,s_{n-1} - s_{n-2},\quad c = 2\cos\frac{2\pi f_0}{f_д};\qquad \boxed{\,|X(f_0)|^2 = s_{N-1}^2 + s_{N-2}^2 - c\,s_{N-1}s_{N-2}\,}$$

Щоб рішення не залежало від гучності, потужність тону порівнюють з енергією блока $E = \sum x_n^2$:

$$\eta = \frac{2|X(f_0)|^2}{N\,E},$$

для чистого тону $\eta = 1$, для суми двох однакових тонів — по 0,5, для шуму — близько $2/N$.

### ⚙️ Декодер DTMF на алгоритмі Герцеля <a class="anchor" id="fw-goertzel"></a>

Кожній клавіші телефону відповідає пара тонів: рядок (697, 770, 852, 941 Гц) і стовпець (1209, 1336, 1477, 1633 Гц). Традиційний розмір блока для $f_д = 8$ кГц — 205 відліків, $\Delta f = 39$ Гц, що менше за різницю сусідніх тонів. Приймаємо потік через DMA з подвійним буфером.
''')
nb.c('dtmf', r'''
#include "acq.h"

#define B 205U                        /* блок 25,6 мс */
static volatile uint16_t buf[2 * B];
static const float tone[8] = { 697, 770, 852, 941, 1209, 1336, 1477, 1633 };
static float coef[8];
volatile float eta[8];                /* частки енергії в останньому блоці */
char digits[16];                      /* розпізнаний номер */
volatile uint32_t count, cyc;

static float goertzel(const float *x, uint32_t n, float c)
{
    float s0, s1 = 0.0f, s2 = 0.0f;
    for (uint32_t i = 0; i < n; i++) { s0 = x[i] + c * s1 - s2; s2 = s1; s1 = s0; }
    return s1 * s1 + s2 * s2 - c * s1 * s2;
}

static void process(const volatile uint16_t *in)
{
    static const char key[4][5] = { "123A", "456B", "789C", "*0#D" };
    static float x[B];
    static char last;
    float energy = 1e-6f, mean = 0.0f;
    uint32_t row = 0, col = 4;
    char now = 0;

    for (uint32_t i = 0; i < B; i++) mean += in[i];
    mean /= B;
    for (uint32_t i = 0; i < B; i++) { x[i] = (in[i] - mean) / 2048.0f; energy += x[i] * x[i]; }
    for (uint32_t k = 0; k < 8; k++) eta[k] = 2.0f * goertzel(x, B, coef[k]) / ((float)B * energy);
    for (uint32_t k = 1; k < 4; k++) {
        if (eta[k] > eta[row]) row = k;
        if (eta[4 + k] > eta[col]) col = 4 + k;
    }
    if (energy > 0.5f && eta[row] > 0.25f && eta[col] > 0.25f) now = key[row][col - 4U];
    if (now && now != last && count < sizeof digits - 1U) digits[count++] = now;
    last = now;                       /* новий символ - лише після паузи або зміни */
}

void DMA1_Channel1_IRQHandler(void)
{
    uint32_t isr = DMA1->ISR;
    DMA1->IFCR = DMA_IFCR_CGIF1;
    cyc = CYCLES(process((isr & DMA_ISR_HTIF1) ? &buf[0] : &buf[B]));
}

int main(void)
{
    acq_init(8000);
    for (uint32_t k = 0; k < 8; k++) coef[k] = 2.0f * cosf(2.0f * PI_F * tone[k] / 8000.0f);
    stream_start(buf, 0, 2 * B);
    while (1) __WFI();
}
''', '-I{LIB} -O2')
nb.code(r'''
rows_, cols_ = [697, 770, 852, 941], [1209, 1336, 1477, 1633]; KEY = {c: (rows_[i], cols_[j]) for i, r in enumerate(('123A', '456B', '789C', '*0#D')) for j, c in enumerate(r)}
rng = np.random.default_rng(3)
def dial(number, on=.07, off=.05, amp=.45, noise=.05):
    def u(t):
        k, r = divmod(t, on + off); k = int(k); s = rng.normal(0, noise)
        if k < len(number) and r < on: s += amp*sum(math.sin(2*math.pi*f*t) for f in KEY[number[k]])
        return 1.65 + s
    return u
num = '5550#'; m = Board(fw['dtmf']).analog('PA0', dial(num)).run(ms=len(num)*120 + 20)
got = bytes(m.var('digits')).split(b'\0')[0].decode(); print(f"Набрано {num}, розпізнано {got} → {'правильно' if got == num else 'ПОМИЛКА'}")
print(f"Оброблення блока: {m.var('cyc')} {noun(m.var('cyc'), 'такт')} = {m.var('cyc')/16e3:.2f} мс із {205/8:.1f} мс; на один тон і відлік — близько {m.var('cyc')/205/8:.0f} тактів (разом із підготовкою блока); завантаження {m.cpu_load():.0%}")
m1 = Board(fw['dtmf']).analog('PA0', dial('9', on=.2)).run(ms=80); e = m1.var('eta'); fig, ax = plt.subplots(figsize=(9, 3.2)); ax.bar([str(f) for f in rows_ + cols_], e, color=[GREEN if f in KEY['9'] else GRAY for f in rows_ + cols_]); ax.axhline(.25, color=RED, ls='--', lw=1.2, label='поріг'); ax.legend(); ax.set_ylabel('$\\eta$'); ax.set_xlabel('частота, Гц'); ax.set_title('Клавіша «9»: частки енергії за Герцелем'); plt.tight_layout(); plt.show()
''')
nb.md(r'''
Такий самий детектор із двома частотами (1200 і 2200 Гц) демодулює FSK-сигнал, який ми синтезували в Лекції 12: на кожному бітовому інтервалі порівнюють $|X(f_1)|^2$ і $|X(f_0)|^2$.

### Швидке перетворення Фур'є

Якщо частот багато або вони невідомі, вигідніше обчислити всі відліки одразу. Алгоритм Кулі — Тьюкі за основою 2 розкладає ДПФ довжини $N = 2^m$ на два ДПФ удвічі коротші (парні та непарні відліки), ті — ще на два і так далі. Базова операція — «метелик»:

$$A' = A + W_N^kB,\qquad B' = A - W_N^kB,\qquad W_N^k = e^{-j2\pi k/N}.$$

Перед початком відліки переставляють у порядку **обернених бітів** номера. Для $N = 256$ маємо $\frac{256}{2}\cdot8 = 1024$ метелики замість 65 536 комплексних множень прямого ДПФ.
''')
nb.code(r'''
with schemdraw.Drawing(fontsize=12) as d:
    for x0, s in ((0, 'Перестановка: обернені біти, N = 8'),):
        for i in range(8):
            j = int(f'{i:03b}'[::-1], 2); text(d, 0, -i*.7, f'x[{i}]  {i:03b}', fontsize=11); arrow(d, (1.2, -i*.7 + .1), (4.2, -j*.7 + .1)); text(d, 5.5, -i*.7, f'{i:03b}', fontsize=11)
    text(d, 2.8, .9, 'Перестановка (N = 8)', fontsize=12)
    x = 9; text(d, x - .6, -1.2, 'A'); text(d, x - .6, -3.7, 'B'); circ(d, x + 4.2, -1.1, '+'); circ(d, x + 4.2, -3.6, '+'); circ(d, x + 1.6, -3.6, '×'); arrow(d, (x, -1.1), (x + 3.82, -1.1)); arrow(d, (x, -3.6), (x + 1.22, -3.6)); arrow(d, (x + 1.98, -3.6), (x + 3.82, -3.6)); arrow(d, (x + 1.6, -4.7), (x + 1.6, -3.98)); text(d, x + 1.6, -5.1, '$W_N^k$')
    d.add(elm.Dot().at((x + 2.4, -1.1))); d.add(elm.Dot().at((x + 2.7, -3.6))); arrow(d, (x + 2.4, -1.1), (x + 3.95, -3.32)); arrow(d, (x + 2.7, -3.6), (x + 3.95, -1.38)); text(d, x + 3.5, -4.05, '−', fontsize=15); arrow(d, (x + 4.58, -1.1), (x + 6, -1.1)); arrow(d, (x + 4.58, -3.6), (x + 6, -3.6)); text(d, x + 6.6, -1.2, "A'"); text(d, x + 6.6, -3.7, "B'"); text(d, x + 3, .9, 'Метелик', fontsize=12)
''')
nb.md(r'''
### ⚙️ Власне ШПФ проти NumPy <a class="anchor" id="fw-fft"></a>

Уся функція займає два десятки рядків. Таблицю синусів обчислюємо один раз. На вхід — два тони: 1500 Гц і вдесятеро слабший 2125 Гц; $f_д = 16$ кГц, $\Delta f = 62{,}5$ Гц.
''')
nb.c('fft', r'''
#include "acq.h"

#define LOG2N 8U
#define N (1U << LOG2N)
volatile uint16_t raw[N];
float re[N], im[N];
static float wr[N / 2], wi[N / 2];    /* повертальні множники W = exp(-j2πk/N) */
volatile uint32_t cyc;

static void fft_init(void)
{
    for (uint32_t k = 0; k < N / 2U; k++) {
        wr[k] = cosf(2.0f * PI_F * (float)k / (float)N);
        wi[k] = -sinf(2.0f * PI_F * (float)k / (float)N);
    }
}

static __attribute__((noinline)) void fft(void)
{
    for (uint32_t i = 1; i < N; i++) {                     /* перестановка */
        uint32_t j = __RBIT(i) >> (32U - LOG2N);           /* одна інструкція ядра */
        if (i < j) {
            float t = re[i]; re[i] = re[j]; re[j] = t;
            t = im[i]; im[i] = im[j]; im[j] = t;
        }
    }
    for (uint32_t half = 1; half < N; half *= 2U) {        /* етапи: 2, 4, 8 … N */
        uint32_t step = N / (2U * half);
        for (uint32_t k = 0; k < half; k++) {
            float c = wr[k * step], s = wi[k * step];
            for (uint32_t a = k; a < N; a += 2U * half) {
                uint32_t b = a + half;
                float tr = c * re[b] - s * im[b], ti = c * im[b] + s * re[b];
                re[b] = re[a] - tr; im[b] = im[a] - ti;
                re[a] += tr;        im[a] += ti;
            }
        }
    }
}

int main(void)
{
    acq_init(16000);
    fft_init();
    capture(raw, N);
    for (uint32_t i = 0; i < N; i++) { re[i] = ((float)raw[i] - 2048.0f) / 2048.0f; im[i] = 0.0f; }
    cyc = CYCLES(fft());
    while (1) __WFI();
}
''', '-I{LIB} -O2')
nb.code(r'''
m = Board(fw['fft']).analog('PA0', lambda t: 1.65 + math.sin(2*math.pi*1500*t) + .1*math.sin(2*math.pi*2125*t)).run(ms=45)
x = (np.array(m.var('raw'), float) - 2048)/2048; X = np.array(m.var('re')) + 1j*np.array(m.var('im')); R = np.fft.fft(x); f = np.arange(129)*16000/256
fig, ax = plt.subplots(figsize=(10, 3.9)); ax.plot(f/1e3, dB(X[:129]/128), color=BLUE, lw=4, alpha=.35, label='МК'); ax.plot(f/1e3, dB(R[:129]/128), color=RED, lw=1, label='NumPy'); ax.set_ylim(-110, 12); ax.set_xlabel('f, кГц'); ax.set_ylabel('дБ відносно шкали'); ax.legend(loc='upper right', ncol=2); plt.tight_layout(); plt.show()
compare([('амплітуда 1500 Гц', 1/1.65, abs(X[24])/128, ''), ('амплітуда 2125 Гц', .1/1.65, abs(X[34])/128, '')])
c = m.var('cyc'); print(f'Найбільша різниця з NumPy: {abs(X - R).max():.1e}; {c} {noun(c, "такт")} = {c/1024:.0f} на метелик; на 170 МГц це {c/170:.0f} мкс, а блок збирається {256/16:.0f} мс')
''')
nb.md(r'''
**Герцель чи ШПФ?** Герцель для $M$ частот коштує приблизно $MN$ операцій MAC, ШПФ — близько $2N\log_2N$. Для кількох частот вигідніший Герцель; він до того ж не потребує пам'яті під увесь блок і працює за довільного $N$ та довільної частоти.

### 🔬 Розтікання спектра та вікна <a class="anchor" id="demo-leak"></a>

ДПФ «вважає», що буфер періодично повторюється. Якщо в ньому не ціле число періодів, на стику виникає стрибок і енергія розтікається по всьому спектру, ховаючи слабкі сигнали. Вікно плавно зводить краї до нуля: бічні пелюстки падають, а головна розширюється.
''')
nb.code(r'''
def show_leak(k=24.5, win='прямокутне', weak=-50):
    N = 256; n = np.arange(N); x = np.sin(2*np.pi*k*n/N) + 10**(weak/20)*np.sin(2*np.pi*40*n/N); w = WIN[win](N); X = np.fft.rfft(x*w)/w.sum()*2
    fig, ax = plt.subplots(1, 2, figsize=(13, 3.9), gridspec_kw=dict(width_ratios=[1, 1.7])); y = np.r_[x*w, x*w]; ax[0].plot(np.arange(180, 332), y[180:332], color=BLUE, lw=1.3); ax[0].axvline(256, color=RED, ls='--', lw=1.2); ax[0].set_title('Стик двох копій буфера'); ax[0].set_xlabel('n')
    ax[1].plot(dB(X), color=VIOLET, lw=1.5); ax[1].plot([40], [weak], 'v', color=GREEN, ms=9, label=f'слабкий сигнал {weak} дБ'); ax[1].set_ylim(-120, 14); ax[1].set_xlim(0, 80); ax[1].set_xlabel('номер відліку спектра k'); ax[1].set_ylabel('дБ'); ax[1].legend(loc='upper right', fontsize=9); ax[1].set_title(f'Вікно: {win}'); plt.tight_layout(); plt.show()
interact(show_leak, k=widgets.FloatSlider(value=24.5, min=20, max=30, step=.1, description='періодів', continuous_update=False), win=widgets.Dropdown(options=list(WIN), value='прямокутне', description='вікно'), weak=widgets.IntSlider(value=-50, min=-80, max=-10, step=5, description='слабкий, дБ', continuous_update=False));
''')
nb.questions('тони та спектр', [
    ('Треба розрізнити тони 1000 і 1010 Гц. Яким має бути час спостереження?', 'Щонайменше $1/10$ Гц $= 0{,}1$ с; з вікном Ганна — приблизно вдвічі більше.'),
    ('$N = 512$, $f_д = 44{,}1$ кГц. Якій частоті відповідає відлік $k = 40$?', '$40\\cdot44100/512 = 3445$ Гц.'),
    ('Чому для дійсного сигналу досить відліків $0\\ldots N/2$?', 'Спектр дійсного сигналу спряжено-симетричний: $X[N-k] = X^*[k]$, друга половина не несе нової інформації.'),
    ('Вхід має частоту 2,4 відліку ДПФ. Чи допоможе збільшити $N$ удвічі?', 'Розтікання лишиться (4,8 — теж не ціле), але пелюстки зосередяться у вужчій смузі частот. Радикально допомагає вікно.')])

# ================================================================= 6
nb.md(r'''
---

# CORDIC і демодуляція радіосигналів <a class="anchor" id="radio"></a>

''' + nb.goals(['Обчислювати синус, фазу та модуль апаратним блоком CORDIC', 'Пояснювати перенесення спектра квадратурним змішувачем', 'Демодулювати АМ і ЧМ на мікроконтролері']) + nb.concepts([
    ('CORDIC', 'Алгоритм обертання вектора послідовністю додавань і зсувів; у STM32G4 — окремий обчислювальний блок'),
    ('Квадратурні складові I, Q', 'Проєкції сигналу на косинус і синус опорного коливання; разом зберігають і амплітуду, і фазу'),
    ('Комплексна обвідна', '$z = I + jQ$: $|z|$ — амплітуда (АМ), швидкість зміни $\\arg z$ — відхилення частоти (ЧМ)'),
    ('Проріджування (decimation)', 'Зниження частоти дискретизації після фільтра, який прибрав усе понад нову $f_д/2$')]) + r'''

Кут для CORDIC задають як частку $\pi$ у форматі Q31: число $-1\ldots1$ відповідає $-\pi\ldots\pi$. Це збігається з накопичувачем фази DDS (Лекція 12): 32-розрядна фаза, прочитана як число зі знаком, і є готовим аргументом. Програма записує аргумент у `CORDIC->WDATA` і читає результат з `CORDIC->RDATA`; якщо обчислення ще триває, шина сама затримає читання. Блок виконує 4 ітерації за такт, тож максимальна точність (24 ітерації) потребує 6 тактів, а залишкова похибка синуса за RM0440 не перевищує $2^{-19}$.

### ⚙️ CORDIC проти sinf() <a class="anchor" id="fw-cordic"></a>
''')
nb.c('cordic', r'''
#include "acq.h"

#define N 200U
float y_lib[N], y_tab[N], y_cor[N], table[256];
volatile uint32_t c_lib, c_tab, c_cor;

static inline float cordic_sin(int32_t phase)              /* phase: Q31, частки pi */
{
    CORDIC->WDATA = (uint32_t)phase;
    return (float)(int32_t)CORDIC->RDATA * (1.0f / 2147483648.0f);
}

int main(void)
{
    const uint32_t step = 21474836U * 2U;                  /* 0,01 оберту на відлік */
    uint32_t ph;
    acq_init(16000);
    CORDIC->CSR = 1U | (6U << CORDIC_CSR_PRECISION_Pos);   /* функція 1 - синус, 6 тактів */
    for (uint32_t i = 0; i < 256U; i++) table[i] = sinf(2.0f * PI_F * (float)i / 256.0f);
    ph = 0; c_lib = CYCLES(for (uint32_t i = 0; i < N; i++, ph += step) y_lib[i] = sinf((float)(int32_t)ph * (PI_F / 2147483648.0f)));
    ph = 0; c_tab = CYCLES(for (uint32_t i = 0; i < N; i++, ph += step) y_tab[i] = table[ph >> 24]);
    ph = 0; c_cor = CYCLES(for (uint32_t i = 0; i < N; i++, ph += step) y_cor[i] = cordic_sin((int32_t)ph));
    while (1) __WFI();
}
''', '-I{LIB} -O2')
nb.code(r'''
m = Board(fw['cordic']).run(ms=20); th = 2*np.pi*(np.arange(200)*(21474836*2 % 2**32) % 2**32)/2**32
print(f"{'Спосіб':<26}{'тактів на синус':>16}{'найбільша похибка':>20}")
for name, yv, cv in (('sinf() з newlib', 'y_lib', 'c_lib'), ('таблиця 256 відліків', 'y_tab', 'c_tab'), ('CORDIC, 6 тактів', 'y_cor', 'c_cor')): print(f"{name:<26}{m.var(cv)/200:>16.0f}{abs(np.array(m.var(yv)) - np.sin(th)).max():>20.1e}")
print('\nМодель не враховує затримку шини на час обчислення: на платі додайте до рядка CORDIC до 6 тактів.')
print(f'Межа за RM0440: 2^-19 = {2**-19:.1e}; похибка таблиці ≈ 2π/256 = {2*np.pi/256:.1e}')
''')
nb.md(r'''
### Квадратурний приймач

Перемножимо сигнал $x(t) = A(t)\cos(2\pi f_нt + \varphi(t))$ на косинус і мінус синус частоти $f_н$ та відфільтруємо подвоєну частоту:

$$I = \tfrac12A\cos\varphi,\qquad Q = \tfrac12A\sin\varphi \quad\Rightarrow\quad \boxed{\,A = 2\sqrt{I^2+Q^2},\qquad \Delta f = \frac{1}{2\pi}\frac{d\varphi}{dt}\,}$$

Амплітудна модуляція схована в $A(t)$, частотна — у похідній фази. На відміну від діодного детектора, фаза опорного коливання нам байдужа, а мале розходження частот не заважає АМ і дає лише сталий зсув ЧМ.

**Хитрість цифрового радіо.** Якщо вибрати $f_д = 4f_н$, то косинус у моменти відліків набуває значень $1, 0, -1, 0$, а мінус синус — $0, -1, 0, 1$. Множення зникає! З кожних чотирьох відліків дістаємо пару

$$I = x_0 - x_2,\qquad Q = x_3 - x_1,$$

причому сталу складову АЦП (середину шкали) віднімання усуває саме, а частота даних падає вчетверо.
''')
nb.code(r'''
with schemdraw.Drawing(fontsize=11) as d:
    arrow(d, (-3.6, 0), (-2.2, 0)); text(d, -3.2, .3, '$x(t)$'); box(d, -1.0, 0, 2.4, 1.4, 'АЦП\n$f_д = 4f_н$', '#dbeafe'); wire(d, (.2, 0), (1.2, 0)); d.add(elm.Dot().at((1.2, 0)))
    for y, a, b in ((1.5, '1, 0, −1, 0', 'I'), (-1.5, '0, −1, 0, 1', 'Q')):
        wire(d, (1.2, 0), (1.2, y)); arrow(d, (1.2, y), (2.22, y)); circ(d, 2.6, y, '×'); s = 1 if y > 0 else -1; arrow(d, (2.6, y + s*1.2), (2.6, y + s*.38)); text(d, 2.6, y + s*1.55 - .1, a, fontsize=11); arrow(d, (2.98, y), (4.3, y)); box(d, 5.5, y, 2.4, 1.2, 'сума 4,\n↓4, ФНЧ', '#fef3c7'); arrow(d, (6.7, y), (8.4, y)); text(d, 7.5, y + .25, b, fontsize=12)
    box(d, 9.7, 0, 2.6, 4.4, 'CORDIC:\n(I, Q) →\nмодуль,\nфаза', '#dcfce7'); arrow(d, (11.0, 1.5), (15.8, 1.5)); text(d, 13.4, 1.8, '|z| → АМ', fontsize=11); arrow(d, (11.0, -1.5), (12.4, -1.5)); box(d, 13.4, -1.5, 2.0, 1.2, 'Δφ/Δt', '#fce7f3'); arrow(d, (14.4, -1.5), (15.8, -1.5)); text(d, 15.6, -1.2, 'ЧМ', fontsize=11)
''')
nb.md(r'''
### ⚙️ Приймач АМ і ЧМ <a class="anchor" id="fw-rx"></a>

Несуча $f_н = 10$ кГц подається на PA0, $f_д = 40$ кГц. Прошивка працює блоками по 80 відліків (2 мс), одним викликом CORDIC (функція «фаза») отримує і фазу, і модуль. Результат іде в ЦАП (PA4) з тією самою частотою 40 кГц, кожне значення повторюється 4 рази. Різниця фаз у форматі Q31 природно «перевертається» через $\pm\pi$ разом з `uint32_t`, тож розгортати фазу не треба. Макрос `FM` вибирає вид демодуляції.
''')
nb.c('rx', r'''
#include "acq.h"

#ifndef FM
#define FM 0                          /* 0 - АМ, 1 - ЧМ */
#endif
#define B 80U                         /* блок: 2 мс, кратно 4 */
static volatile uint16_t in[2 * B], out[2 * B];
volatile uint32_t cyc;

typedef struct { float s1, s2; } state_t;

static inline float lowpass(state_t *s, float x)           /* 2 кГц за частоти 10 кГц, Q = 0,707 */
{
    float y = 0.2065721f * x + s->s1;
    s->s1 = 0.4131442f * x + 0.3695274f * y + s->s2;
    s->s2 = 0.2065721f * x - 0.1958157f * y;
    return y;
}

static void process(const volatile uint16_t *x, volatile uint16_t *y)
{
    static state_t fi, fq;
    static uint32_t prev;
    for (uint32_t n = 0; n < B; n += 4U) {
        float i = lowpass(&fi, (float)(x[n] - x[n + 2]) / 8192.0f);
        float q = lowpass(&fq, (float)(x[n + 3] - x[n + 1]) / 8192.0f);
        CORDIC->WDATA = (uint32_t)(int32_t)(i * 2147483648.0f);
        CORDIC->WDATA = (uint32_t)(int32_t)(q * 2147483648.0f);
        uint32_t phase = CORDIC->RDATA;                    /* arg z / pi, Q31 */
        int32_t mag = (int32_t)CORDIC->RDATA;              /* |z|, Q31 */
        int32_t v = FM ? (int32_t)(phase - prev) >> 19     /* pi за 0,1 мс = 5 кГц -> 4096 кодів */
                       : (mag >> 18) - 2048;               /* повна шкала 0,5 -> 4096 кодів */
        prev = phase;
        uint16_t code = (uint16_t)__USAT(2048 + v, 12);
        for (uint32_t k = 0; k < 4U; k++) y[n + k] = code;
    }
}

void DMA1_Channel1_IRQHandler(void)
{
    uint32_t isr = DMA1->ISR, h = (isr & DMA_ISR_HTIF1) ? 0U : B;
    DMA1->IFCR = DMA_IFCR_CGIF1;
    cyc = CYCLES(process(&in[h], &out[h]));                /* ЦАП зараз читає іншу половину */
}

int main(void)
{
    for (uint32_t k = 0; k < 2U * B; k++) out[k] = 2048;
    acq_init(40000);
    CORDIC->CSR = 2U | (6U << CORDIC_CSR_PRECISION_Pos) | CORDIC_CSR_NARGS | CORDIC_CSR_NRES;
    stream_start(in, out, 2 * B);
    while (1) __WFI();
}
''', '-I{LIB} -O2')
nb.code(r'''
fc, Fm, ma, dev = 10e3, 500.0, .6, 1500.0                          # несуча, тон повідомлення, глибина АМ, девіація ЧМ
am = lambda t: 1.65 + .8*(1 + ma*math.sin(2*math.pi*Fm*t))*math.cos(2*math.pi*fc*t + 1)
fm = lambda t: 1.65 + 1.2*math.cos(2*math.pi*fc*t - dev/Fm*math.cos(2*math.pi*Fm*t))
fw['rx_fm'] = build(src['rx'], opt='-O2', defs=['FM=1'], extra=f'-I{LIB}')
fig, ax = plt.subplots(2, 2, figsize=(13, 5.6), sharex=True); out = {}
for j, (name, f_, sig) in enumerate((('АМ', fw['rx'], am), ('ЧМ', fw['rx_fm'], fm))):
    m = Board(f_).analog('PA0', sig).run(ms=36); t = np.linspace(16e-3, 22e-3, 2400); ax[0, j].plot(t*1e3, [sig(v) for v in t], color=GRAY, lw=.8); ax[0, j].set_title(f'{name}: вхід PA0 (несуча 10 кГц)'); ax[0, j].set_ylim(-.1, 3.4)
    o = np.array(m.aout['PA4'][1:]); tt, v = o[:, 0], o[:, 1]; q = (tt > 16e-3) & (tt < 22e-3); ax[1, j].step(tt[q]*1e3, v[q], where='post', color=RED, lw=1.4); ax[1, j].set_title(f'{name}: вихід ЦАП PA4'); ax[1, j].set_ylim(-.1, 3.4); ax[1, j].set_xlabel('t, мс')
    w = (tt >= 12e-3) & (tt < 32e-3 - 1e-6); ts_, vs = tt[w], v[w]; C = lambda f: 2*abs(np.mean(vs*np.exp(-2j*np.pi*f*ts_))); out[name] = (vs.mean(), C(Fm), C(2*Fm), m)
plt.tight_layout(); plt.show()
Hs = abs(freqz([.2065721, .4131442, .2065721], [1, -.3695274, .1958157], [Fm], 10e3)[0])                       # ФНЧ на частоті повідомлення
a0 = .8/3.3*4096/2048*2048*2/8192                                    # амплітуда несучої → |z|
compare([('АМ: глибина модуляції m', ma*Hs, out['АМ'][1]/out['АМ'][0], ''), ('АМ: середній рівень на виході', a0/.5*3.3, out['АМ'][0], 'В'),
         ('ЧМ: девіація частоти', dev, out['ЧМ'][1]/3.3*5e3, 'Гц')])
for n_ in out: print(f'{n_}: друга гармоніка {out[n_][2]/out[n_][1]:.1%} від першої; блок обробляється {out[n_][3].var("cyc")} {noun(out[n_][3].var("cyc"), "такт")} із доступних {80*400}; завантаження {out[n_][3].cpu_load():.0%}')
''')
nb.md(r'''
Девіація на виході трохи менша за задану: смуга ЧМ-сигналу за правилом Карсона становить $2(1500+500) = 4$ кГц, і ФНЧ з $f_{зр} = 2$ кГц ослаблює її крайні складові.

Це справжній, хоча й мініатюрний, програмно-визначений радіоприймач (SDR). Щоб прийняти ефірний сигнал, перед АЦП ставлять перетворювач частоти, який переносить станцію на низьку проміжну частоту, та протиаліасний фільтр; решта — цей самий код.
''')
nb.md(nb.box('note', 'неточність синхронності I та Q', r'''
Відліки I і Q узято не одночасно, а зі зсувом на один період дискретизації $1/f_д$. Для вузькосмугового сигналу ($f_{пов} \ll f_н$) це дає малу похибку. У точних приймачах її усувають фільтром-інтерполятором або множать на повний NCO, як у схемі вище, і лише потім проріджують.
'''))
nb.questions('CORDIC і демодуляція', [
    ('Чому різниця фаз у Q31 не потребує перевірки «чи перетнули $\\pi$»?', 'Різниця `uint32_t` обчислюється за модулем $2^{32}$, що точно відповідає повному колу $2\\pi$; після перетворення на `int32_t` маємо найкоротший кут зі знаком.'),
    ('Яку найбільшу девіацію зможе виміряти приймач ЧМ із частотою фазових відліків 10 кГц?', 'Фаза між відліками не повинна змінюватися більш як на $\\pi$, тобто теоретично $\\pm5$ кГц; практично менше, бо сигнал ще обмежує ФНЧ.'),
    ('Опорна частота відрізняється від несучої на 50 Гц. Що буде на виході АМ і ЧМ?', 'Модуль не зміниться, АМ приймається правильно. На виході ЧМ з\'явиться сталий зсув, що відповідає 50 Гц.')])

# ================================================================= 7
nb.md(r'''
---

# Бюджет реального часу <a class="anchor" id="budget"></a>

''' + nb.goals(['Обчислювати кількість тактів, доступних на один відлік', 'Планувати завантаження із запасом', 'Знаходити резерви швидкодії']) + nb.concepts([
    ('Бюджет', '$C_{дост} = f_{ядра}/f_д$ — тактів на один відлік'),
    ('Завантаження', '$\\rho = C_{витр}/C_{дост}$; має бути меншим за 1 у **найгіршому** випадку'),
    ('Затримка блока', 'Від $B/f_д$ до $2B/f_д$ за подвійного буфера')]) + r'''

$$\boxed{\,\rho = \frac{f_д\sum_iC_i}{f_{ядра}} \lesssim 0{,}7\,}$$

Запас 30 % потрібен для інших переривань, затримок Flash і майбутніх змін. **Приклад.** $f_{ядра} = 170$ МГц, $f_д = 48$ кГц: на відлік припадає 3541 такт. Фільтр з 64 коефіцієнтів по 8 тактів витратить 512 тактів, тобто 14 % бюджету.

Блокове оброблення вигідне: накладні витрати на вхід у переривання (12 тактів), збереження регістрів і підготовку покажчиків діляться на $B$ відліків. Нижче зберемо виміряні в цій лекції такти та подивимося, що вміщується в бюджет.
''')
nb.code(r'''
B_ = {'FIR-32, float': mcu.var('cyc')/256, 'FIR-32, Q15 SIMD': cyc_[3], 'дві біквадратні ланки': m2.var('cyc')/256, 'ШПФ 256 (на відлік)': c/256, 'приймач ЧМ': out['ЧМ'][3].var('cyc')/80}
def show_budget(fcpu=170, fs=48):
    avail = fcpu*1e3/fs; names = list(B_); v = np.array([B_[n]/avail*100 for n in names]); tot = v.sum(); fig, ax = plt.subplots(figsize=(10, 3.6)); left = 0
    for n, p, col in zip(names, v, (BLUE, GREEN, ORANGE, VIOLET, RED)): ax.barh(0, p, left=left, color=col, alpha=.8, label=f'{n}: {p:.1f} %'); left += p
    ax.axvline(70, color='#b45309', ls='--', lw=1.5); ax.axvline(100, color=RED, lw=2); ax.set_xlim(0, max(110, tot*1.05)); ax.set_ylim(-1.3, .9); ax.set_yticks([]); ax.legend(loc='lower center', ncol=3, fontsize=9); ax.set_xlabel('завантаження процесора, %')
    ax.set_title(f'{avail:.0f} {noun(avail, "такт")} на відлік; усе разом {tot:.0f} % — ' + ('із запасом' if tot < 70 else 'на межі' if tot < 100 else 'НЕ ВСТИГАЄ')); plt.tight_layout(); plt.show()
interact(show_budget, fcpu=widgets.SelectionSlider(options=[16, 48, 80, 170], value=170, description='ядро, МГц', continuous_update=False), fs=widgets.SelectionSlider(options=[8, 16, 48, 96, 192, 400], value=48, description='f_д, кГц', continuous_update=False));
''')
nb.md(r'''
**Коли тактів бракує**, діють у такому порядку:

1. увімкнути оптимізацію `-O2` або `-O3` і перевірити, чи не лишилося прихованого `double`;
2. знизити частоту даних якомога раніше: спершу проріджування, потім складні алгоритми;
3. замінити алгоритм (Герцель замість ШПФ, біквадратна ланка замість довгого FIR);
4. скористатися апаратурою: CORDIC, FMAC (прискорювач фільтрів STM32G4), накопичувач АЦП;
5. перенести гарячі функції в CCM SRAM (Лекція 5), щоб позбутися затримок Flash;
6. перейти на Q15 із SIMD або на бібліотеку CMSIS-DSP від Arm, де ці алгоритми вже оптимізовано.
''')
nb.md(nb.box('mistake', 'вимірювати середнє замість найгіршого', r'''
Обробник, який зазвичай триває 20 % періоду, але раз на секунду друкує рядок через блокуючий `printf()`, зриває реальний час саме в цю мить: 40 символів на 115200 бод тривають 3,5 мс. Вимірюйте **максимум** тактів (`if (t > worst) worst = t;`), а повільні дії виконуйте в головному циклі.
'''))
nb.questions('реальний час', [
    ('Ядро 170 МГц, $f_д = 200$ кГц. Чи встигне фільтр, що потребує 500 тактів на відлік?', 'Доступно 850 тактів, завантаження 59 % — встигне, але запас невеликий.'),
    ('Як зміна розміру блока з 32 до 256 вплине на завантаження й затримку?', 'Завантаження трохи зменшиться (менше переривань), затримка зросте у 8 разів.'),
    ('Чому проріджування ставлять якомога раніше?', 'Усі наступні операції виконуються рідше; зниження частоти вчетверо зменшує їхню вартість учетверо.')])

nb.problems('цифрове оброблення сигналів <a class="anchor" id="tasks"></a>', [
    ('Датчик опитується з $f_д = 1$ кГц, заважає мережева завада 50 Гц та її гармоніки. Запропонуйте найпростіший фільтр і знайдіть його затримку.',
     r'Ковзне середнє з $L = f_д/50 = 20$ відліків має нулі на 50, 100, 150, … Гц. Затримка $(L-1)/2 = 9{,}5$ відліку, тобто 9,5 мс. Реалізація з накопичувачем: одне додавання та одне віднімання на відлік.'),
    ('FIR-фільтр має пропускати до 3 кГц і затримувати від 4 кГц за $f_д = 48$ кГц. Оцініть $L$ для вікна Геммінга та такти на 170 МГц, якщо один MAC коштує 8 тактів. Як зменшити витрати?',
     r'$L = 3{,}3\cdot48/1 \approx 158$. Витрати $158\cdot8 = 1264$ такти на відлік з доступних 3541 — 36 %. Якщо вихід можна прорідити до 12 кГц, обчислюємо лише кожен четвертий вихід: 9 %. FIR це дозволяє, бо не має зворотного зв\'язку.'),
    ('FSK-сигнал 1200/2200 Гц, 1200 бод, $f_д = 9600$ Гц. Скільки відліків у біті та чи розрізнить Герцель ці тони?',
     r'8 відліків на біт; $\Delta f = 9600/8 = 1200$ Гц, а різниця тонів — 1000 Гц, тобто менша за роздільну здатність: тони частково «протікають» один в одного, але порівняння двох потужностей ще працює. Краще підвищити $f_д$ (це не змінює $\Delta f$, але зменшує вплив шуму квантування) та застосувати кореляцію з точними частотами; надійність визначає тривалість біта.'),
    ('Біквадратна ланка з $f_{зр} = 10$ Гц, $f_д = 48$ кГц, $Q=0{,}707$. Обчисліть $a_1$, $a_2$ і поясніть, чому формат Q2.13 тут непридатний.',
     r'$w = 1{,}309\cdot10^{-3}$, $\alpha = 9{,}256\cdot10^{-4}$, $a_1 = -2\cos w/(1+\alpha) = -1{,}9981485$, $a_2 = 0{,}9981502$. Сума $1 + a_1 + a_2 \approx w^2/(1+\alpha) \approx 1{,}71\cdot10^{-6}$ визначає підсилення на нульовій частоті. Крок Q2.13 дорівнює $1{,}2\cdot10^{-4}$ — у десятки разів більший за цю суму, тому після округлення фільтр має зовсім іншу частоту зрізу або стає нестійким. Потрібен `float` (і навіть для нього це межа), Q31 або попереднє проріджування.'),
    ('Приймач АМ працює на $f_н = 12$ кГц. Які $f_д$ і частоту пар I/Q обрати за методом $f_д = 4f_н$ і яка смуга повідомлення можлива?',
     r'$f_д = 48$ кГц, частота пар I/Q — 12 кГц. Комплексний сигнал з частотою 12 кГц охоплює смугу від $-6$ до $+6$ кГц, тобто повідомлення до 6 кГц; з урахуванням спаду фільтра — 4–5 кГц, що відповідає мовному АМ-каналу.')])
nb.finish('від відліків до інформації', r'''
- Частоти $f$ і $|f - kf_д|$ після дискретизації **нерозрізненні**; фільтрувати треба до АЦП.
- **FIR** $y[n]=\sum h_kx[n-k]$ завжди стійкий і може мати лінійну фазу; $L \approx 3{,}3f_д/\Delta f$. **IIR** (біквадратні ланки) дешевший, але потребує перевірки полюсів.
- Правильність DSP-коду доводять **звіркою з еталоном** у NumPy відлік за відліком.
- **Q15** вимагає масштабування та насичення; на Cortex-M4F зручніший `float`, якщо вистачає тактів і немає прихованого `double`.
- **Герцель** вигідний для кількох частот, **ШПФ** — для всього спектра; $\Delta f = f_д/N$, вікно зменшує розтікання.
- **CORDIC** обчислює синус, модуль і фазу за лічені такти. Комплексна обвідна $I + jQ$ дає і АМ ($|z|$), і ЧМ ($d\arg z/dt$).
- Бюджет: $f_{ядра}/f_д$ тактів на відлік, завантаження в **найгіршому** випадку — до 70 %.

У наступній лекції подивимося, як поєднати такий тракт з іншими задачами пристрою: автомати станів, RTOS, сторожовий таймер, тестування.
''', ['Smith S. W. The Scientist and Engineer\'s Guide to Digital Signal Processing. — California Technical Publishing, 1997. — [dspguide.com](https://www.dspguide.com/).',
      'Lyons R. G. Understanding Digital Signal Processing. — 3rd ed. — Pearson, 2010.',
      'STMicroelectronics. AN5325: How to use the CORDIC to perform mathematical functions on STM32 MCUs. Application note.'])

def merge_md(cells):
    """Сусідні текстові комірки (крім картки, змісту й шапки) — в одну."""
    out = cells[:4]
    for c in cells[4:]:
        if c.cell_type == 'markdown' and out[-1].cell_type == 'markdown': out[-1].source += '\n\n' + c.source
        else: out.append(c)
    return out
nb.cells = merge_md(nb.cells)
print(nb.save())

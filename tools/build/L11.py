from nbgen import *

n = NB('11')
n.header(['Синхронне передавання: сигнали SPI, вибір веденого, режими CPOL/CPHA',
          'Швидкість SPI, ціна програмних витрат, ланцюжок пристроїв',
          'Карта регістрів у документації: налаштування радіотрансивера SX1278',
          'Шина I²C: відкритий стік, розрахунок підтягувальних резисторів',
          'Адреси, підтвердження, читання регістрів датчика температури TMP102',
          'Сканер шини, відсутній пристрій, таймаути, відновлення «завислої» шини',
          'Порівняння SPI, I²C та UART; драйвер, який можна перевірити на комп\'ютері'])
n.toc([(0, 'Інтерфейс SPI', 'spi'),
       (1, '🔬 Чотири режими SPI', 'demo-modes'),
       (1, '⚙️ Ідентифікатор мікросхеми пам\'яті', 'fw-id'),
       (0, 'Швидкість SPI та кілька ведених', 'speed'),
       (1, '⚙️ Скільки часу забирає HAL', 'fw-speed'),
       (1, '⚙️ Ланцюжок регістрів і зарано піднятий CS', 'fw-chain'),
       (0, 'Радіотрансивер SX1278: від карти регістрів до драйвера', 'radio'),
       (1, '🔬 Калькулятор несної частоти', 'demo-frf'),
       (1, '⚙️ Драйвер у роботі', 'fw-radio'),
       (1, '⚙️ Той самий драйвер на комп\'ютері', 'fw-host'),
       (0, 'Шина I²C: електрична частина', 'i2c-phy'),
       (1, '🔬 Підтягувальний резистор', 'demo-pullup'),
       (0, 'Шина I²C: протокол', 'i2c-proto'),
       (1, '⚙️ Датчик температури TMP102', 'fw-tmp'),
       (0, 'Коли щось пішло не так', 'errors'),
       (1, '⚙️ Сканер шини', 'fw-scan'),
       (1, '⚙️ Датчик від\'єднали', 'fw-lost'),
       (1, '⚙️ Відновлення завислої шини', 'fw-stuck'),
       (0, 'Що обрати: SPI, I²C чи UART', 'choice'),
       (0, 'Задачі', 'problems'),
       (0, '📌 Підсумок лекції', 'summary'),
       (0, '📚 Рекомендована література', 'references')])
n.setup(r'''
# ---------- допоміжні функції цієї лекції ----------
BLUE, RED, GREEN, ORANGE, VIOLET, GRAY = '#2563eb', '#dc2626', '#16a34a', '#ea580c', '#7c3aed', '#64748b'

def compare(rows, h2='виміряно'):
    """Таблиця «формула / виміряно / відхилення»; рядок: (назва, формула, виміряно, одиниця)."""
    print(f"{'Величина':<44}{'формула':>12}{h2:>12}   од.   відхилення")
    for name, a, b, unit in rows:
        print(f'{name:<44}{a:>12.5g}{b:>12.5g}   {unit:<6}{(b/a - 1)*100:>+8.2f} %')

def spi_wave(ax, mosi, miso, cpol=0, cpha=0):
    """Часова діаграма одного байта SPI. Зелені лінії — моменти відліку."""
    n = 8; T, C = [-1], [cpol]                                  # біт k займає [k, k + 1], відлік — у точці k + 0,5
    for k in range(n): a = k + (0 if cpha else .5); T += [a, a + .5]; C += [1 - cpol, cpol]
    ax.step(T + [n + 1], np.array(C + [cpol])*.8 + 3.6, where='post', color=VIOLET); ax.step([-1, -.5, n + .5, n + 1], np.array([1, 0, 1, 1])*.8 + 4.8, where='post', color=GRAY)
    for y, v, c in ((2.2, mosi, BLUE), (.9, miso, ORANGE)):
        d = [v >> 7 - k & 1 for k in range(n)]
        ax.step([-1] + list(range(n + 1)) + [n + 1], np.array([d[0]] + d + [d[-1]]*2)*.8 + y, where='post', color=c)
        for k in range(n): ax.text(k + .25, y + .4, str(d[k]), ha='center', va='center', fontsize=10, color=c)
    for k in range(n): ax.axvline(k + .5, ymin=.1, ymax=.78, color=GREEN, ls='--', lw=1.1); ax.text(k + .5, .42, f'b{7-k}', ha='center', fontsize=8, color=GRAY)
    ax.set_yticks([1.3, 2.6, 4, 5.2], ['MISO', 'MOSI', 'SCK', 'CS']); ax.set_xlim(-1, n + 1); ax.set_ylim(.3, 5.9); ax.set_xticks([]); ax.grid(False)
    ax.set_title(f'Режим {2*cpol + cpha}: CPOL = {cpol}, CPHA = {cpha}', fontsize=11)

def i2c_wave(log, title='', figsize=(14, 2.7)):
    """Відновлює SCL і SDA за журналом шини: синій — SDA веде МК, помаранчевий — ведений."""
    fig, ax = plt.subplots(figsize=figsize); x = 0; X, Y = [-1], [1]; prev = 1; ax.plot([-1, 0], [2.4, 2.4], color=BLUE, lw=1.8)
    def sda(a, b, lv, c):
        nonlocal prev
        ax.plot([a, a, b], [1.4 + prev, 1.4 + lv, 1.4 + lv], color=c, lw=1.8); prev = lv
    def cond(name):
        ax.axvline(x + .6, color=RED, ls='--', lw=1); ax.text(x + .6, 3.25, name, ha='center', fontsize=8.5, color=RED, bbox=dict(fc='white', ec='none', pad=1))
    for ev in log:
        k = ev[0]
        if k == 'S':
            if x: X.append(x + .3); Y.append(1)                        # повторний СТАРТ: спершу SCL = 1
            sda(x, x + .6, 1, BLUE); sda(x + .6, x + 1.2, 0, BLUE); cond('СТАРТ'); X.append(x + 1); Y.append(0); x += 1.2; val, own = ev[1] << 1 | ev[2], BLUE
        elif k == 'P':
            X.append(x + .3); Y.append(1); sda(x, x + .6, 0, BLUE); sda(x + .6, x + 1, 1, BLUE); cond('СТОП'); x += 1; continue
        else: val, own = ev[1], BLUE if k == 'W' else ORANGE
        ack = ev[3] if k == 'S' else ev[2]
        for i in range(9):
            X += [x + i + .35, x + i + .85]; Y += [1, 0]
            sda(x + i, x + i + 1, val >> 7 - i & 1 if i < 8 else 1 - ack, own if i < 8 else (ORANGE if own == BLUE else BLUE))
        ax.annotate('', (x, 2.65), (x + 8, 2.65), arrowprops=dict(arrowstyle='<->', color=GRAY, lw=.8))
        ax.text(x + 4, 2.76, f"адреса 0x{ev[1]:02X}, {'читання' if ev[2] else 'запис'}" if k == 'S' else f'0x{val:02X}', ha='center', fontsize=9)
        ax.text(x + 8.5, 2.62, 'A' if ack else 'N', ha='center', fontsize=9, weight='bold', color=GREEN if ack else RED); x += 9
    ax.plot([x, x + 1], [1.4 + prev]*2, color=BLUE, lw=1.8); ax.step(X + [x + 1], Y + [Y[-1]], where='post', color=VIOLET, lw=1.3)
    ax.set_yticks([.5, 1.9], ['SCL', 'SDA']); ax.set_xticks([]); ax.grid(False); ax.set_xlim(-1, x + 1); ax.set_ylim(-.15, 3.6)
    if title: ax.set_title(title, fontsize=12)
    plt.tight_layout(); plt.show()

def bus_log(mcu, t0=0, t1=1e9):
    """Журнал емулятора у формі для i2c_wave()."""
    return [(k, v, rnw, ack) if k == 'S' else (k,) if k == 'P' else (k, v, ack) for t, k, v, rnw, ack in mcu.i2c_log if t0 <= t <= t1]
''')

# ================================================================= 1. SPI
n.md('---\n\n' + n.section('Інтерфейс SPI', 'spi', 1) + '\n\n' + n.goals([
    'Пояснювати призначення ліній SCK, MOSI, MISO, CS і принцип обміну зсувними регістрами',
    'Обирати режим CPOL/CPHA за часовою діаграмою з документації',
    'Налаштовувати SPI1 засобами HAL і керувати вибором веденого']) + n.concepts([
    ('SPI', 'Serial Peripheral Interface: синхронний дуплексний інтерфейс з окремою лінією тактування'),
    ('SCK', 'Тактовий сигнал; його завжди формує ведучий (master)'),
    ('MOSI / MISO', 'Лінії даних від ведучого до веденого та навпаки; у нових документах — SDO/SDI або COPI/CIPO'),
    ('CS (NSS)', 'Вибір веденого: активний рівень 0; спад починає транзакцію, наростання завершує'),
    ('CPOL', 'Рівень SCK у стані спокою'),
    ('CPHA', 'За яким фронтом SCK беруть відлік: 0 — за першим, 1 — за другим')]))
n.md(r'''
UART (Лекція 10) економить провід тактування, але платить за це: швидкості сторін мають збігатися, а кожен байт несе два службові біти. **SPI** робить навпаки: ведучий сам видає тактовий сигнал SCK. Тепер швидкість може бути якою завгодно й навіть змінюватися посеред байта, бо ведений рахує фронти, а не час.

Усередині кожної сторони є зсувний регістр. З кожним тактом SCK ведучий висуває біт у лінію MOSI, а ведений — у лінію MISO, і обидва всувають прийняте. Після восьми тактів сторони **обмінялися** байтами. Звідси три наслідки:

* SPI завжди працює в обидва боки одночасно. Щоб прочитати байт, ведучий мусить щось передати, байдуже що, аби утворити тактовий сигнал.
* Ведений не може почати обмін сам. Якщо в нього з'явилися дані, він повідомляє про це окремим виводом (наприклад, DIO0 у радіотрансивера), а МК реагує перериванням EXTI.
* Підтвердження немає. Якщо пристрій не під'єднано, МК «прочитає» 0xFF або 0x00 і не помітить помилки. Тому першим читають регістр з відомим значенням.
''')
n.code(r'''
with schemdraw.Drawing(fontsize=11, unit=2) as d:
    side = lambda names, s: [elm.IcPin(name=q, side=s, slot=f'{len(names) - i}/{len(names)}') for i, q in enumerate(names)]
    m = d.add(elm.Ic(pins=side(['PA5 SCK', 'PA7 MOSI', 'PA6 MISO', 'PB6 CS1', 'PB5 CS2'], 'right'), size=(3.2, 5)).at((0, 0)).label('STM32G431, SPI1', loc='top'))
    a = d.add(elm.Ic(pins=side(['SCK', 'MOSI', 'MISO', 'CS'], 'left'), size=(2.6, 3.6)).at((10.5, 2.6)).label('Ведений 1', loc='right'))
    b = d.add(elm.Ic(pins=side(['SCK', 'MOSI', 'MISO', 'CS'], 'left'), size=(2.6, 3.6)).at((10.5, -2.6)).label('Ведений 2', loc='right'))
    M, A, B = m.absanchors, a.absanchors, b.absanchors
    def path(*pts, color='black'):
        for p, q in zip(pts, pts[1:]): d.add(elm.Line(color=color).endpoints(p, q))
    for pin, s, x, c in (('PA5 SCK', 'SCK', 6.2, VIOLET), ('PA7 MOSI', 'MOSI', 7.0, BLUE), ('PA6 MISO', 'MISO', 7.8, ORANGE)):
        p = M[pin]; path(p, (x, p[1]), color=c); path(A[s], (x, A[s][1]), (x, B[s][1]), B[s], color=c); d.add(elm.Dot(color=c).at((x, p[1])))
    p = M['PB6 CS1']; path(p, (8.6, p[1]), (8.6, A['CS'][1]), A['CS']); p = M['PB5 CS2']; path(p, (5.2, p[1]), (5.2, B['CS'][1]), B['CS'])
''')
n.md(r'''
*Один ведучий, два ведені.* Лінії SCK, MOSI і MISO спільні, а CS у кожного веденого власний. Поки CS = 1, ведений ігнорує SCK і тримає MISO у високоімпедансному стані, щоб не заважати сусідові. Одночасно активним може бути лише один CS.

### Чотири режими

Єдиного стандарту на SPI немає, тому виробники обирають, за яким фронтом змінювати дані, а за яким читати. Два біти, CPOL і CPHA, дають чотири комбінації. Правило одне: дані змінюються за одним фронтом, а відлік беруть за протилежним, коли лінія вже встановилася.
''')
n.code(r'''
fig, axs = plt.subplots(2, 2, figsize=(13, 6.6))
for k, ax in enumerate(axs.flat): spi_wave(ax, 0xB4, 0x69, k >> 1, k & 1)
plt.tight_layout(); plt.show()
''')
n.md(r'''
Придивіться до зелених ліній (моменти відліку). У режимах **0 і 3** відлік припадає на **наростання** SCK, у режимах 1 і 2 — на спад. Тому багато мікросхем підтримують одразу режими 0 і 3: для них важливе наростання, а рівень спокою неістотний.

Як прочитати режим у документації, якщо його не названо числом:

1. Рівень SCK до першого такту при CS = 0 дає CPOL.
2. Фраза на кшталт «data is sampled on the rising edge» або вертикальні лінії setup/hold на діаграмі показують фронт відліку. Якщо це перший фронт SCK, то CPHA = 0, якщо другий, то CPHA = 1.

### 🔬 Чотири режими SPI <a class="anchor" id="demo-modes"></a>

Перевірте себе: оберіть режим і визначте за діаграмою, яким фронтом беруть відлік.
''')
n.code(r'''
def modes_demo(mode=0, mosi=0x9F, miso=0xEF):
    fig, ax = plt.subplots(figsize=(11, 3.6)); spi_wave(ax, mosi, miso, mode >> 1, mode & 1); plt.tight_layout(); plt.show()
    lead, trail = ('спад', 'наростання') if mode >> 1 else ('наростання', 'спад')
    print(f"У спокої SCK = {mode >> 1}; перший фронт — {lead}; відлік беруть за {'другим' if mode & 1 else 'першим'} фронтом: {trail if mode & 1 else lead}")

interact(modes_demo, mode=widgets.Dropdown(options=[0, 1, 2, 3], value=0, description='Режим'),
         mosi=widgets.IntSlider(value=0x9F, min=0, max=255, description='MOSI', continuous_update=False),
         miso=widgets.IntSlider(value=0xEF, min=0, max=255, description='MISO', continuous_update=False));
''')
n.md(r'''
### ⚙️ Ідентифікатор мікросхеми пам'яті <a class="anchor" id="fw-id"></a>

Мікросхеми SPI Flash на команду 0x9F відповідають трьома байтами: код виробника, тип, обсяг. Наприклад, W25Q64JV дає EF 40 17. Це зручна перша перевірка з'єднання.

Ведені пристрої опишемо в Python. Клас `SpiDevice` рахує байти від спаду CS і реагує на неправильний режим: якщо фронти не збігаються, біти зсуваються на один розряд. Це спрощення: справжня мікросхема в такому разі працює на межі зміни даних, і зсув трапляється не завжди.
''')
n.code(r'''
class SpiDevice:
    """Ведений SPI. Нащадок визначає byte(k, b): відповідь на k-й байт після спаду CS."""
    modes = (0, 3)                                             # підтримувані режими
    def attach(self, mcu, cs='PB6'):
        self.mcu, self.cs, self.last, self.k, self.carry = mcu, cs, None, 0, 0
        mcu.spi_attach(self, cs); return self
    def xfer(self, b):
        falls = len(self.mcu.edges(self.cs, rising=False))
        if falls != self.last: self.last, self.k = falls, 0      # новий спад CS — нова транзакція
        cr1 = self.mcu.reg('SPI1.CR1'); mode = (cr1 >> 1 & 1)*2 + (cr1 & 1)
        if mode not in self.modes: b, self.carry = self.carry << 7 | b >> 1, b & 1
        r = self.byte(self.k, b); self.k += 1
        return r

class Flash(SpiDevice):
    ident = (0xEF, 0x40, 0x17)
    def byte(self, k, b):
        if k == 0: self.cmd = b
        return self.ident[k - 1] if self.cmd == 0x9F and 1 <= k <= 3 else 0xFF
''', hidden=False)
n.c('spi_id', r'''
#include "course.h"
#include <stdio.h>
#ifndef SPI_MODE
#define SPI_MODE 0
#endif
#ifndef CS_PER_BYTE
#define CS_PER_BYTE 0
#endif

static SPI_HandleTypeDef hspi1;

static void cs(int level) { HAL_GPIO_WritePin(GPIOB, GPIO_PIN_6, level ? GPIO_PIN_SET : GPIO_PIN_RESET); }

static void spi1_init(uint32_t prescaler)
{
    GPIO_InitTypeDef gpio = {0};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_SPI1_CLK_ENABLE();

    cs(1);                                              /* спершу рівень 1, потім режим виходу */
    gpio.Pin = GPIO_PIN_6;
    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOB, &gpio);

    gpio.Pin = GPIO_PIN_5 | GPIO_PIN_6 | GPIO_PIN_7;    /* SCK, MISO, MOSI */
    gpio.Mode = GPIO_MODE_AF_PP;
    gpio.Alternate = GPIO_AF5_SPI1;
    HAL_GPIO_Init(GPIOA, &gpio);

    hspi1.Instance = SPI1;
    hspi1.Init.Mode = SPI_MODE_MASTER;
    hspi1.Init.Direction = SPI_DIRECTION_2LINES;
    hspi1.Init.DataSize = SPI_DATASIZE_8BIT;
    hspi1.Init.CLKPolarity = SPI_MODE >> 1 ? SPI_POLARITY_HIGH : SPI_POLARITY_LOW;
    hspi1.Init.CLKPhase = SPI_MODE & 1 ? SPI_PHASE_2EDGE : SPI_PHASE_1EDGE;
    hspi1.Init.NSS = SPI_NSS_SOFT;                      /* CS керуємо самі */
    hspi1.Init.BaudRatePrescaler = prescaler;
    hspi1.Init.FirstBit = SPI_FIRSTBIT_MSB;
    if (HAL_SPI_Init(&hspi1) != HAL_OK) Error_Handler();
}

int main(void)
{
    uint8_t tx[4] = {0x9F}, rx[4] = {0};                /* команда і три порожні байти для тактування */
    HAL_Init(); clock_170mhz(); console_init(115200);
    spi1_init(SPI_BAUDRATEPRESCALER_32);                /* 170 / 32 = 5,3 МГц */

#if CS_PER_BYTE                                         /* помилка: CS піднімається після кожного байта */
    for (int i = 0; i < 4; i++) { cs(0); HAL_SPI_TransmitReceive(&hspi1, &tx[i], &rx[i], 1, 10); cs(1); }
#else
    cs(0);
    HAL_SPI_TransmitReceive(&hspi1, tx, rx, 4, 10);
    cs(1);
#endif
    printf("%02X %02X %02X\r\n", rx[1], rx[2], rx[3]);
    while (1) __WFI();
}
''', 'hal')
n.code(r'''
print(f"{'Варіант прошивки':<34}{'прочитано':<12} очікували EF 40 17")
for name, defs in (('режим 0', []), ('режим 3', ['SPI_MODE=3']), ('режим 1 (хибний)', ['SPI_MODE=1']), ('режим 2 (хибний)', ['SPI_MODE=2']), ('режим 0, CS після кожного байта', ['CS_PER_BYTE=1'])):
    mcu = Board(build(src['spi_id'], hal=True, defs=defs)); Flash().attach(mcu); mcu.run(ms=3)
    got = mcu.uart_text().strip(); print(f"{name:<34}{got:<12} {'✅' if got == 'EF 40 17' else '⚠️ помилка'}")
    if not defs: ok = mcu
low, high = ok.edges('PB6', rising=False)[0], ok.edges('PB6')[-1]
compare([('частота SCK = 170 МГц / 32', 170/32, ok.spi_log[0][4]/1e6, 'МГц')])
print(f'CS = 0 протягом {(high - low)*1e6:.2f} мкс, з них на лінії 4·8/f_SCK = {32/(170/32):.2f} мкс')
''', hidden=False)
n.md(r'''
Режими 0 і 3 дають правильну відповідь. У хибних режимах мікросхема отримала зсунуту команду 0x4F, не впізнала її та промовчала. Лінія MISO лишилася у спокої, тому прочитано FF FF FF. Так само виглядає обрив проводу, тож `FF FF FF` або `00 00 00` означає «перевір режим, CS і монтаж».

Останній рядок таблиці показує іншу часту помилку. Піднятий CS завершує транзакцію, і мікросхема забуває команду, перш ніж встигає відповісти.
''')
n.md(n.box('mistake', 'PA5 — це водночас світлодіод LD2 і SCK', r'''
На NUCLEO-G431RB вивід PA5 за замовчуванням з'єднаний зі світлодіодом LD2. Якщо він використовується як SCK, світлодіод тьмяно світиться під час обміну, і це нормально. Але код, який блимає LD2 через `HAL_GPIO_TogglePin()`, поверх SPI вже не працюватиме: вивід належить блоку SPI1. Плануйте виводи до початку монтажу.
'''))
n.questions('інтерфейс SPI', [
    ('Чому для читання одного байта ведучий мусить передати байт?', 'Лише ведучий формує SCK, а SCK з\'являється тільки під час передавання. Ведений висуває свій біт за кожним тактом, тому без «порожнього» байта тактів не буде.'),
    ('Документація каже: «MOSI is sampled on the rising edge of SCK, SCK idles high». Який це режим?', 'Спокій 1 означає CPOL = 1. Перший фронт після спокою — спад, наростання — другий, отже CPHA = 1. Це режим 3.'),
    ('Два ведені під\'єднано до одного SPI, один потребує режиму 0, другий — режиму 1. Що робити?', 'Перед кожною транзакцією, поки обидва CS = 1, змінювати CPOL/CPHA (для цього SPI вимикають бітом SPE), або рознести пристрої на різні блоки SPI.'),
    ('Навіщо записувати 1 у вивід CS до того, як зробити його виходом?', 'Після скидання регістр ODR нульовий. Якби спершу ввімкнути вихід, на CS з\'явився б короткий рівень 0, тобто хибний початок транзакції.')])

# ================================================================= 2. швидкість
n.md('---\n\n' + n.section('Швидкість SPI та кілька ведених', 'speed', 1) + '\n\n' + n.goals([
    'Обчислювати частоту SCK і тривалість транзакції',
    'Відрізняти час лінії від програмних витрат',
    'Під\'єднувати пристрої ланцюжком і правильно завершувати передавання']) + n.concepts([
    ('Подільник SPI', 'SCK дорівнює частоті шини APB, поділеній на 2, 4, …, 256'),
    ('BSY', 'Прапорець: зсувний регістр ще працює'),
    ('Ланцюжок (daisy chain)', 'Вихід даних одного пристрою з\'єднано зі входом наступного; усі мають спільний CS'),
    ('Засувка (latch)', 'Регістр, що переносить дані зі зсувного регістра на виходи одночасно')]))
n.md(r'''
SPI1 тактується від шини APB2 (у нас 170 МГц), і подільник може мати лише значення $2^k$: SCK дорівнює 85; 42,5; 21,25; 10,6; 5,3; 2,66; 1,33 або 0,66 МГц. Обирають найбільшу частоту, що не перевищує межу **кожної** ланки: веденого (у SX1278, наприклад, 10 МГц), самого МК (DS12589: до 75 МГц для ведучого при живленні 2,7–3,6 В, тому подільник 2 при 170 МГц використовувати не можна) і з'єднання. Проводи макетної плати завдовжки 10–20 см зазвичай обмежують частоту одиницями мегагерців: фронти «дзвенять», і ведений бачить зайві такти.

Час транзакції з $N$ байтів:

$$t = \frac{8N}{f_{SCK}} + t_{прогр},$$

де $t_{прогр}$ — виклики функцій, перевірки прапорців, керування CS. На малих частотах ним можна знехтувати. А на великих?

### ⚙️ Скільки часу забирає HAL <a class="anchor" id="fw-speed"></a>

Порівняємо `HAL_SPI_Transmit()` із коротким циклом на регістрах. Тривалість вимірюємо за рівнем CS.
''')
n.c('spi_speed', r'''
#include "course.h"

static SPI_HandleTypeDef hspi1;
static uint8_t data[16];

/* Передавання через регістри: тримаємо FIFO заповненим. */
static void spi_write_fast(const uint8_t *p, int n)
{
    __IO uint8_t *dr = (__IO uint8_t *)&SPI1->DR;       /* звернення саме байтом: інакше підуть 2 байти */
    while (n--) {
        while (!(SPI1->SR & SPI_SR_TXE)) { }
        *dr = *p++;
    }
    while (SPI1->SR & SPI_SR_FTLVL) { }                 /* FIFO порожнє */
    while (SPI1->SR & SPI_SR_BSY) { }                   /* останній біт вийшов */
    while (SPI1->SR & SPI_SR_FRLVL) (void)*dr;          /* викинути прийняте */
}

int main(void)
{
    GPIO_InitTypeDef gpio = {0};
    HAL_Init(); clock_170mhz();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_SPI1_CLK_ENABLE();
    GPIOB->BSRR = GPIO_PIN_6;
    gpio.Pin = GPIO_PIN_6; gpio.Mode = GPIO_MODE_OUTPUT_PP; gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOB, &gpio);
    gpio.Pin = GPIO_PIN_5 | GPIO_PIN_6 | GPIO_PIN_7; gpio.Mode = GPIO_MODE_AF_PP; gpio.Alternate = GPIO_AF5_SPI1;
    HAL_GPIO_Init(GPIOA, &gpio);

    static const uint32_t presc[] = {SPI_BAUDRATEPRESCALER_256, SPI_BAUDRATEPRESCALER_32,
                                     SPI_BAUDRATEPRESCALER_16, SPI_BAUDRATEPRESCALER_4};
    hspi1.Instance = SPI1;
    hspi1.Init.Mode = SPI_MODE_MASTER;
    hspi1.Init.DataSize = SPI_DATASIZE_8BIT;
    hspi1.Init.NSS = SPI_NSS_SOFT;
    for (unsigned i = 0; i < 4; i++) {
        hspi1.Init.BaudRatePrescaler = presc[i];
        if (HAL_SPI_Init(&hspi1) != HAL_OK) Error_Handler();
        GPIOB->BRR = GPIO_PIN_6;  HAL_SPI_Transmit(&hspi1, data, sizeof data, 10);  GPIOB->BSRR = GPIO_PIN_6;
        __HAL_SPI_ENABLE(&hspi1);
        GPIOB->BRR = GPIO_PIN_6;  spi_write_fast(data, sizeof data);                GPIOB->BSRR = GPIO_PIN_6;
    }
    while (1) __WFI();
}
''', 'hal')
n.code(r'''
mcu = Board(fw['spi_speed']).run(ms=2)
lo = mcu.edges('PB6', rising=False); hi = [x for x in mcu.edges('PB6') if x > lo[0]]; dt = [(b - a)*1e6 for a, b in zip(lo, hi)]
f = [170/k for k in (256, 32, 16, 4)]; ideal = [128/x for x in f]
print(f"{'SCK, МГц':>9}{'лінія, мкс':>13}{'HAL, мкс':>11}{'регістри, мкс':>16}{'понад лінію, HAL':>19}{'регістри':>11}")
for i, x in enumerate(f): print(f'{x:>9.2f}{ideal[i]:>13.2f}{dt[2*i]:>11.2f}{dt[2*i+1]:>16.2f}{dt[2*i]/ideal[i] - 1:>18.0%}{dt[2*i+1]/ideal[i] - 1:>12.0%}')
fig, ax = plt.subplots(figsize=(9, 3.6)); x = np.arange(4)
for k, (y, s, c) in enumerate(((ideal, '8N/f (лише лінія)', GRAY), (dt[0::2], 'HAL_SPI_Transmit()', BLUE), (dt[1::2], 'регістри', GREEN))): ax.bar(x + .26*(k - 1), y, .24, label=s, color=c)
ax.set_yscale('log'); ax.set_xticks(x, [f'{v:.2f}'.replace('.', ',') + ' МГц' for v in f]); ax.set_ylabel('CS = 0, мкс'); ax.set_xlabel('Частота SCK'); ax.legend(); ax.set_title('Транзакція з 16 байтів'); plt.tight_layout(); plt.show()
''', hidden=False)
n.md(r'''
На 0,66 МГц усі три значення майже збігаються. На десятках мегагерців помітну частку часу забирає **програма**: поки вона перевіряє прапорці, таймаути й лічильники, лінія може простоювати. Тому для дисплеїв, АЦП і пам'яті, які справді використовують швидкість SPI, передавання доручають DMA (Лекція 12). Для кількох регістрів датчика HAL цілком достатньо.

### ⚙️ Ланцюжок регістрів і зарано піднятий CS <a class="anchor" id="fw-chain"></a>

Якщо пристроїв багато, на кожен CS потрібен вивід МК. Альтернатива — **ланцюжок**: дані проходять крізь перший пристрій у другий. Так вмикають зсувні регістри 74HC595, драйвери світлодіодів, цифрові атенюатори. За одну транзакцію передають $N$ байтів для $N$ пристроїв, причому **перший переданий байт потрапляє в найдальший** пристрій. Усі виходи оновлюються одночасно, за наростанням на вході засувки, який під'єднано до CS.
''')
n.code(r'''
with schemdraw.Drawing(fontsize=11, unit=2) as d:
    pins = [elm.IcPin(name='SER', side='left', slot='3/3'), elm.IcPin(name='SRCLK', side='left', slot='2/3'), elm.IcPin(name='RCLK', side='left', slot='1/3'), elm.IcPin(name="QH'", side='right', slot='3/3'), elm.IcPin(name='QA…QH', side='right', slot='1/3')]
    a = d.add(elm.Ic(pins=pins, size=(3.4, 3.4)).at((3.5, 0)).label('74HC595 № 1 (ближній)', loc='top')); b = d.add(elm.Ic(pins=pins, size=(3.4, 3.4)).at((11, 0)).label('74HC595 № 2 (дальній)', loc='top'))
    A, B = a.absanchors, b.absanchors
    def path(*pts, color='black'):
        for p, q in zip(pts, pts[1:]): d.add(elm.Line(color=color).endpoints(p, q))
    for s, t, c, y, x in (('SER', 'MOSI PA7', BLUE, None, 0), ('SRCLK', 'SCK PA5', VIOLET, -.8, 2.3), ('RCLK', 'CS PB6', GREEN, -1.5, 1.5)):
        p = A[s]; path((.6, p[1]), p, color=c); d.add(elm.Label().at((-.5, p[1] - .12)).label(t, color=c))
        if y is not None: x2 = B[s][0] - (.5 if s == 'SRCLK' else 1.1); path((x, p[1]), (x, y), (x2, y), (x2, B[s][1]), B[s], color=c); d.add(elm.Dot(color=c).at((x, p[1])))
    path(A["QH'"], B['SER'], color=BLUE)
''')
n.c('chain', r'''
#include "stm32g4xx.h"
#ifndef WAIT_BSY
#define WAIT_BSY 0                    /* 0 — помилка: чекаємо лише на TXE */
#endif

static void chain_write(uint8_t near, uint8_t far)
{
    __IO uint8_t *dr = (__IO uint8_t *)&SPI1->DR;
    GPIOB->BRR = 1u << 6;                                /* CS = 0 */
    while (!(SPI1->SR & SPI_SR_TXE)) { }
    *dr = far;                                           /* перший байт піде в найдальший регістр */
    while (!(SPI1->SR & SPI_SR_TXE)) { }
    *dr = near;
    while (!(SPI1->SR & SPI_SR_TXE)) { }
#if WAIT_BSY
    while (SPI1->SR & SPI_SR_FTLVL) { }                  /* спершу спорожніє FIFO, */
    while (SPI1->SR & SPI_SR_BSY) { }                    /* потім зсувний регістр */
#endif
    GPIOB->BSRR = 1u << 6;                               /* наростання переносить дані на виходи */
}

int main(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_GPIOBEN;
    RCC->APB2ENR |= RCC_APB2ENR_SPI1EN;
    (void)RCC->APB2ENR;
    GPIOB->BSRR = 1u << 6;
    GPIOB->MODER = (GPIOB->MODER & ~(3u << 12)) | (1u << 12);          /* PB6 — вихід */
    GPIOA->AFR[0] = (GPIOA->AFR[0] & ~0xF0F00000u) | 0x50500000u;      /* PA5, PA7: AF5 */
    GPIOA->MODER = (GPIOA->MODER & ~(0x33u << 10)) | (0x22u << 10);
    SPI1->CR2 = (7u << SPI_CR2_DS_Pos) | SPI_CR2_FRXTH;                /* 8 бітів */
    SPI1->CR1 = SPI_CR1_MSTR | SPI_CR1_SSM | SPI_CR1_SSI | (3u << SPI_CR1_BR_Pos);    /* 16 МГц / 16 */
    SPI1->CR1 |= SPI_CR1_SPE;
    chain_write(0x3C, 0xA5);
    while (1) __WFI();
}
''')
n.code(r'''
class Chain595:
    """Два регістри 74HC595 ланцюжком: зсувають за SCK завжди, виходи оновлюють за наростанням RCLK (PB6)."""
    def attach(self, mcu): self.mcu, self.hist = mcu, [(0, 0)]; mcu.spi_attach(self); return self
    def xfer(self, b): self.hist.append((self.mcu.t, (self.hist[-1][1] << 8 | b) & 0xFFFF)); return 0xFF
    def outputs(self): t = self.mcu.edges('PB6')[-1]; v = [v for q, v in self.hist if q <= t][-1]; return v & 255, v >> 8

for wait in (0, 1):
    mcu = Board(build(src['chain'], defs=[f'WAIT_BSY={wait}'])); chain = Chain595().attach(mcu); mcu.run(us=100)
    a, b = chain.outputs(); cs = (mcu.edges('PB6')[-1] - mcu.edges('PB6', rising=False)[-1])*1e6
    print(f"{'чекаємо на FTLVL і BSY' if wait else 'чекаємо лише на TXE':<24} CS = 0: {cs:5.1f} мкс (два байти на 1 МГц — 16 мкс); № 1 = 0x{a:02X}, № 2 = 0x{b:02X}", '✅' if (a, b) == (0x3C, 0xA5) else '⚠️ очікували 0x3C і 0xA5')
''', hidden=False)
n.md(n.box('mistake', 'CS підняли за прапорцем TXE', r'''
`TXE` означає «у FIFO є місце», а не «все передано». Останні байти ще йдуть лінією, а CS уже піднято: ведений отримає обрізану команду. Правильний порядок: дочекатися `FTLVL = 0`, потім `BSY = 0`, і лише тоді піднімати CS. Функції HAL з очікуванням роблять це самі. У режимах `_IT` і `_DMA` CS піднімають у зворотному виклику, наприклад `HAL_SPI_TxRxCpltCallback()`, а не одразу після запуску.
'''))
n.questions('швидкість та ланцюжок', [
    ('Ведений допускає 10 МГц, APB2 = 170 МГц. Який подільник обрати?', '170/16 = 10,6 МГц — уже забагато. Беремо 32: 5,3 МГц. Якщо потрібно ближче до 10 МГц, зменшують частоту APB2.'),
    ('Чому в регістр DR пишуть через вказівник на байт?', 'Запис півслова у DR за 8-бітового формату кладе у FIFO одразу два байти (пакування даних). Ширина звернення визначає кількість байтів.'),
    ('У ланцюжку з чотирьох регістрів потрібно змінити лише другий. Скільки байтів передати?', 'Усі чотири: дані проходять крізь увесь ланцюжок. Програма має пам\'ятати поточний стан усіх пристроїв.')])

# ================================================================= 3. радіо
n.md('---\n\n' + n.section('Радіотрансивер SX1278: від карти регістрів до драйвера', 'radio', 1) + '\n\n' + n.goals([
    'Знаходити в документації протокол доступу, карту регістрів і вимоги до порядку дій',
    'Обчислювати вміст регістрів за формулами документації',
    'Писати драйвер, що не залежить від HAL, і перевіряти його без плати']) + n.concepts([
    ('Трансивер', 'Мікросхема, що містить радіопередавач і радіоприймач'),
    ('Карта регістрів (register map)', 'Таблиця адрес, полів, прав доступу та значень після скидання'),
    ('Пакетний доступ (burst)', 'Читання чи запис кількох сусідніх регістрів за одну транзакцію'),
    ('Крок синтезатора $F_{STEP}$', 'Найменша зміна несної частоти: $F_{XOSC}/2^{19}$'),
    ('Драйвер', 'Функції, що ховають регістри мікросхеми за зрозумілими діями')]))
n.md(r'''
SX1276/77/78/79 фірми Semtech — поширені трансивери з модуляціями LoRa, FSK та OOK. SX1278 використовують у модулях на діапазон 433 МГц. Усе налаштування виконують через SPI. Розберемо, що треба знайти в документації (Datasheet SX1276/77/78/79, розділ про SPI та карта регістрів).

**Крок 1. Протокол доступу.** CPOL = 0, CPHA = 0, до 10 МГц, старший біт перший. Перший байт — адреса: старший біт `wnr` дорівнює 1 для запису і 0 для читання, решта 7 бітів — номер регістра. Далі йдуть дані; за пакетного доступу адреса збільшується сама.

**Крок 2. Регістр для перевірки.** `RegVersion` (0x42) містить 0x12.

**Крок 3. Потрібні регістри.**

| Адреса | Назва | Після скидання | Зміст |
|---|---|---|---|
| 0x01 | RegOpMode | 0x09 | біт 7 — LongRangeMode (LoRa), біти 2–0 — режим: 000 сон, 001 очікування |
| 0x06 | RegFrfMsb | 0x6C | несна частота, біти 23–16 |
| 0x07 | RegFrfMid | 0x80 | несна частота, біти 15–8 |
| 0x08 | RegFrfLsb | 0x00 | несна частота, біти 7–0 |
| 0x42 | RegVersion | 0x12 | версія кристала |

**Крок 4. Формули та обмеження дрібним шрифтом.** Несна частота

$$F_{RF} = F_{STEP}\cdot Frf, \qquad F_{STEP} = \frac{F_{XOSC}}{2^{19}} = \frac{32\ \text{МГц}}{524288} \approx 61{,}035\ \text{Гц}.$$

Нова частота враховується лише після запису молодшого байта. Біт LongRangeMode змінюється **тільки в режимі сну**, а в інших режимах такий запис ігнорується. Для скидання вивід NRESET утримують у 0 протягом 100 мкс, відпускають і чекають 5 мс.

**Приклад 1.** Для 433,92 МГц: $Frf = 433{,}92\cdot10^6\cdot2^{19}/(32\cdot10^6) = 7\,109\,345{,}3 \to 7\,109\,345 = \text{0x6C7AE1}$. Отже, у регістри 0x06…0x08 пишемо 6C, 7A, E1. Похибка округлення не перевищує половини кроку, тобто близько 31 Гц. Це набагато менше за похибку кварцового резонатора: лише 10 ppm на цій частоті становить 4,3 кГц.
''')
n.code(r'''
bitfield([(7, 7, 'LoRa'), (6, 5, 'модуляція'), (4, 4, 'резерв', '#94a3b8'), (3, 3, 'НЧ'), (2, 0, 'режим')], 'RegOpMode (0x01) у режимі FSK/OOK, після скидання 0x09', width=8, value=0x09, figsize=(11, 2.0)); plt.show()
''')
n.md('*Поля RegOpMode:* LoRa — LongRangeMode, модуляція — ModulationType, НЧ — LowFrequencyModeOn (регістри нижнього діапазону частот), режим — Mode.')
n.md(r'''
### 🔬 Калькулятор несної частоти <a class="anchor" id="demo-frf"></a>

Перевірте розрахунок для інших частот у межах 433,05–434,79 МГц. Рожевим показано смугу сигналу LoRa завширшки 125 кГц.
''')
n.code(r'''
def frf_demo(f_MHz=433.92, ppm=10):
    f = f_MHz*1e6; step = 32e6/2**19; k = round(f/step); act = k*step; xt = f*ppm*1e-6
    print(f'Frf = {k} = 0x{k:06X}   →   0x06: {k >> 16:02X}, 0x07: {k >> 8 & 255:02X}, 0x08: {k & 255:02X}')
    print(f'Фактична частота {act/1e6:.6f} МГц, похибка округлення {act - f:+.1f} Гц; похибка резонатора ±{ppm} ppm — ±{xt:.0f} Гц')
    fig, ax = plt.subplots(figsize=(10, 2.2)); ax.axvspan(-62.5, 62.5, color='#db2777', alpha=.10, label='смуга сигналу 125 кГц'); ax.axvspan(-xt/1e3, xt/1e3, color=ORANGE, alpha=.35, label='можливий зсув через резонатор')
    ax.axvline((act - f)/1e3, color=BLUE, label='після округлення Frf'); ax.set_xlim(-80, 80); ax.set_yticks([]); ax.set_xlabel('Відхилення від заданої частоти, кГц'); ax.legend(loc='upper center', bbox_to_anchor=(.5, 1.32), ncol=3, fontsize=9, frameon=False); plt.tight_layout(); plt.show()

interact(frf_demo, f_MHz=widgets.FloatSlider(value=433.92, min=433.05, max=434.79, step=0.005, readout_format='.3f', description='f, МГц', continuous_update=False),
         ppm=widgets.IntSlider(value=10, min=0, max=50, description='Кварц, ppm', continuous_update=False));
''')
n.md(r'''
### Драйвер з чистим інтерфейсом

Найпростіше викликати `HAL_SPI_…` просто з функцій драйвера. Але тоді його не можна ні перевірити без плати, ні перенести на інший МК. Зробимо інакше: драйвер отримує **дві функції** — «вибрати/відпустити» та «обміняти байт» — у структурі `sx_bus_t`. На платі туди записують функції на основі HAL, у тесті — заглушки.
''')
n.code(r'''
with schemdraw.Drawing(fontsize=11, unit=1.6) as d:
    box = lambda x, y, w, h, t, c=None: d.add((flow.Box(w=w, h=h).fill(c) if c else flow.Box(w=w, h=h)).at((x, y)).anchor('center').label(t))
    a = box(0, 0, 5.6, 1.2, 'Програма: sx_set_frequency()'); b = box(0, -2.2, 5.6, 1.5, 'Драйвер SX1278:\nрегістри, формули', '#dcfce7'); c = box(0, -4.5, 5.6, 1.2, 'sx_bus_t: select(), xfer()', '#fef9c3')
    e = box(-2.9, -6.9, 4.6, 1.4, 'HAL: SPI1, PB6\n(плата)'); g = box(2.9, -6.9, 4.6, 1.4, 'масив regs[128]\n(тест на ПК)', '#dbeafe')
    d.add(elm.Arrow().endpoints(a.S, b.N)); d.add(elm.Arrow().endpoints(b.S, c.N))
    d.add(elm.Arrow().endpoints((-1.8, c.S[1]), (-1.8, e.N[1]))); d.add(elm.Arrow().endpoints((1.8, c.S[1]), (1.8, g.N[1])))
''')
n.c('radio', r'''
#include <stdint.h>
#include <stddef.h>

/* ---------- драйвер: жодного слова про STM32 ---------- */
typedef struct {
    void    (*select)(int on);                       /* 1 — почати транзакцію (CS = 0) */
    uint8_t (*xfer)(uint8_t out);                    /* обмін одним байтом */
} sx_bus_t;

enum { SX_OP_MODE = 0x01, SX_FRF_MSB = 0x06, SX_VERSION = 0x42 };
enum { SX_SLEEP = 0x00, SX_STANDBY = 0x01, SX_LOW_FREQ = 0x08, SX_LORA = 0x80 };

uint8_t sx_read(const sx_bus_t *bus, uint8_t reg)
{
    bus->select(1);
    bus->xfer(reg & 0x7F);                           /* wnr = 0: читання */
    uint8_t v = bus->xfer(0);
    bus->select(0);
    return v;
}

void sx_write(const sx_bus_t *bus, uint8_t reg, const uint8_t *data, size_t n)
{
    bus->select(1);
    bus->xfer(reg | 0x80);                           /* wnr = 1: запис */
    while (n--) bus->xfer(*data++);                  /* адреса збільшується сама */
    bus->select(0);
}

static void sx_mode(const sx_bus_t *bus, uint8_t v) { sx_write(bus, SX_OP_MODE, &v, 1); }

/* 0 — успіх, -1 — мікросхема не відповідає, -2 — режим LoRa не ввімкнувся */
int sx_init(const sx_bus_t *bus)
{
    if (sx_read(bus, SX_VERSION) != 0x12) return -1;
#ifndef SKIP_SLEEP
    sx_mode(bus, SX_LOW_FREQ | SX_SLEEP);            /* LongRangeMode змінюється лише уві сні */
    sx_mode(bus, SX_LORA | SX_LOW_FREQ | SX_SLEEP);
#endif
    sx_mode(bus, SX_LORA | SX_LOW_FREQ | SX_STANDBY);
    return sx_read(bus, SX_OP_MODE) == (SX_LORA | SX_LOW_FREQ | SX_STANDBY) ? 0 : -2;
}

void sx_set_frequency(const sx_bus_t *bus, uint32_t hz)
{
    uint32_t frf = (uint32_t)((((uint64_t)hz << 19) + 16000000u) / 32000000u);   /* з округленням */
    uint8_t b[3] = {(uint8_t)(frf >> 16), (uint8_t)(frf >> 8), (uint8_t)frf};
    sx_write(bus, SX_FRF_MSB, b, 3);
}

/* ---------- прив'язка до плати ---------- */
#ifndef UNIT_TEST
#include "course.h"
#include <stdio.h>

static SPI_HandleTypeDef hspi1;

static void board_select(int on) { HAL_GPIO_WritePin(GPIOB, GPIO_PIN_6, on ? GPIO_PIN_RESET : GPIO_PIN_SET); }
static uint8_t board_xfer(uint8_t out)
{
    uint8_t in = 0;
    HAL_SPI_TransmitReceive(&hspi1, &out, &in, 1, 10);
    return in;
}
static const sx_bus_t radio = {board_select, board_xfer};

static void board_init(void)
{
    GPIO_InitTypeDef gpio = {0};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_SPI1_CLK_ENABLE();
    board_select(0);
    gpio.Pin = GPIO_PIN_6; gpio.Mode = GPIO_MODE_OUTPUT_PP; gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOB, &gpio);
    gpio.Pin = GPIO_PIN_5 | GPIO_PIN_6 | GPIO_PIN_7; gpio.Mode = GPIO_MODE_AF_PP; gpio.Alternate = GPIO_AF5_SPI1;
    HAL_GPIO_Init(GPIOA, &gpio);
    hspi1.Instance = SPI1;
    hspi1.Init.Mode = SPI_MODE_MASTER;
    hspi1.Init.DataSize = SPI_DATASIZE_8BIT;
    hspi1.Init.NSS = SPI_NSS_SOFT;                      /* CPOL = 0, CPHA = 0: нульові значення */
    hspi1.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_32;       /* 5,3 МГц < 10 МГц */
    if (HAL_SPI_Init(&hspi1) != HAL_OK) Error_Handler();

    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_1, GPIO_PIN_RESET);          /* PB1 — NRESET трансивера */
    gpio.Pin = GPIO_PIN_1; gpio.Mode = GPIO_MODE_OUTPUT_PP;
    HAL_GPIO_Init(GPIOB, &gpio);
    HAL_Delay(1);                                                  /* потрібно щонайменше 100 мкс */
    gpio.Mode = GPIO_MODE_INPUT;                                   /* відпустити вивід */
    HAL_GPIO_Init(GPIOB, &gpio);
    HAL_Delay(5);
}

int main(void)
{
    HAL_Init(); clock_170mhz(); console_init(115200);
    board_init();
    int err = sx_init(&radio);
    if (!err) sx_set_frequency(&radio, 433920000);
    uint8_t mode = sx_read(&radio, SX_OP_MODE), f1 = sx_read(&radio, 0x06), f2 = sx_read(&radio, 0x07), f3 = sx_read(&radio, 0x08);
    printf("init %d, op_mode %02X, frf %02X%02X%02X\r\n", err, mode, f1, f2, f3);
    while (1) __WFI();
}
#endif
''', 'hal')
n.md(r'''
### ⚙️ Драйвер у роботі <a class="anchor" id="fw-radio"></a>

Віртуальний SX1278 відтворює описані вище правила: доступ до регістрів, пакетний режим, значення після скидання та заборону змінювати LongRangeMode поза сном. Радіочастотної частини він, звісно, не має. Запустимо правильну прошивку і варіант, у якому пропущено перехід у сон.
''')
n.code(r'''
class SX1278(SpiDevice):
    """Регістрова модель SX1278 (лише описане в тексті)."""
    modes = (0,)
    def __init__(self): self.r = {0x01: 0x09, 0x06: 0x6C, 0x07: 0x80, 0x08: 0x00, 0x42: 0x12}
    def byte(self, k, b):
        if k == 0: self.wnr, self.a = b >> 7, b & 0x7F; return 0
        old = self.r.get(self.a, 0)
        if self.wnr and self.a != 0x42:                             # RegVersion лише для читання
            if self.a == 0x01 and old & 7: b = b & 0x7F | old & 0x80    # не сон: біт 7 не змінюється
            self.r[self.a] = b
        self.a += self.a != 0; return old                           # адреса FIFO (0) не збільшується
    def f_rf(self): return (self.r[6] << 16 | self.r[7] << 8 | self.r[8])*32e6/2**19

for name, defs in (('правильна', []), ('без сну', ['SKIP_SLEEP'])):
    mcu = Board(build(src['radio'], hal=True, defs=defs)); sx = SX1278().attach(mcu); mcu.run(ms=14)
    print(f'Прошивка {name:<10}:', mcu.uart_text().strip(), f'  LoRa увімкнено: {"так" if sx.r[1] >> 7 else "ні"}')
    if not defs: good, rad = mcu, sx
compare([('несна частота', 433.92, rad.f_rf()/1e6, 'МГц')])
tr = [(x[2], x[3]) for x in good.spi_log]; k = next(i for i, (b, _) in enumerate(tr) if b == 0x86)
print('Транзакція запису частоти, MOSI:', ' '.join(f'{b:02X}' for b, _ in tr[k:k + 4]), '  MISO:', ' '.join(f'{r:02X}' for _, r in tr[k:k + 4]), '(попередній вміст)')
''', hidden=False)
n.md(r'''
Без переходу в сон мікросхема мовчки проігнорувала біт LoRa, а драйвер помітив це, бо **прочитав регістр назад**. Код −2 одразу показує, де шукати. Без такої перевірки радіо «просто не працювало б».

### ⚙️ Той самий драйвер на комп'ютері <a class="anchor" id="fw-host"></a>

Тепер підставимо замість SPI масив і перевіримо обчислення для кількох частот. У тексті драйвера не змінено жодного рядка.
''')
n.code(r'''
TEST = r"""
#include <stdio.h>
static uint8_t regs[128], cmd;
static int pos, transactions;
static void    fake_select(int on) { pos = 0; transactions += on; }
static uint8_t fake_xfer(uint8_t b)
{
    if (pos++ == 0) { cmd = b; return 0; }
    uint8_t *r = &regs[(cmd & 0x7F) + pos - 2], old = *r;
    if (cmd & 0x80) *r = b;
    return old;
}

int main(void)
{
    const sx_bus_t bus = {fake_select, fake_xfer};
    int bad = 0;
    bad += sx_init(&bus) != -1;                       /* «мікросхеми немає»: версія 0x00 */
    regs[SX_VERSION] = 0x12;
    bad += sx_init(&bus) != 0;
    static const struct { uint32_t hz, frf; } t[] = {{434000000, 0x6C8000}, {433920000, 0x6C7AE1}, {868000000, 0xD90000}};
    for (int i = 0; i < 3; i++) {
        int before = transactions;
        sx_set_frequency(&bus, t[i].hz);
        uint32_t frf = (uint32_t)regs[6] << 16 | regs[7] << 8 | regs[8];
        int ok = frf == t[i].frf && transactions == before + 1;
        bad += !ok;
        printf("%-4s %u Hz -> %06X\n", ok ? "ok" : "BAD", (unsigned)t[i].hz, (unsigned)frf);
    }
    printf("помилок: %d\n", bad);
    return bad;
}
"""
print(host_test({'test.c': '#define UNIT_TEST\n' + src['radio'] + TEST}))
''', hidden=False)
n.md(n.box('note', 'перед першим увімкненням передавача', r'''
* Передавач не вмикають без антени або еквівалента навантаження: відбита потужність може пошкодити вихідний каскад.
* Дозволені смуги, потужність і частку часу передавання визначає національне регулювання. Перевірте їх для свого діапазону та застосування. Для лабораторної перевірки зручно з'єднати два модулі кабелем через атенюатор.
* Живлення модуля — 3,3 В з конденсаторами поруч: під час передавання струм зростає стрибком.
'''))
n.questions('драйвер трансивера', [
    ('Чому частоту записують однією транзакцією з трьох байтів?', 'Нове значення враховується після запису молодшого байта. Пакетний запис гарантує порядок MSB → MID → LSB, а також утричі зменшує кількість циклів CS.'),
    ('У чому користь структури з вказівниками на функції порівняно з прямим викликом HAL?', 'Драйвер можна компілювати й перевіряти на комп\'ютері та переносити на інший МК. Ціна — непрямий виклик, кілька тактів на байт.'),
    ('sx_read(0x42) повернула 0x24 замість 0x12. Що перевірити?', '0x24 — це 0x12, зсунуте на один біт. Схоже на неправильний CPHA або зайвий фронт SCK через «дзвін» на довгих проводах.'),
    ('Навіщо uint64_t у обчисленні Frf?', '433 920 000 · 2¹⁹ ≈ 2,3·10¹⁴ не вміщується в 32 біти (до 4,29·10⁹). Без перетворення результат був би хибним без жодного попередження.')])

# ================================================================= 4. I2C фізика
n.md('---\n\n' + n.section('Шина I²C: електрична частина', 'i2c-phy', 1) + '\n\n' + n.goals([
    'Пояснювати, чому лінії I²C мають відкритий стік і підтягувальні резистори',
    'Розраховувати межі опору за ємністю шини та швидкістю']) + n.concepts([
    ('I²C', 'Inter-Integrated Circuit: шина з двох проводів, SCL (такт) і SDA (дані), для багатьох пристроїв'),
    ('Відкритий стік (open drain)', 'Вихід може лише замкнути лінію на GND або відпустити її; рівень 1 створює резистор'),
    ('Монтажне «І»', 'Лінія дорівнює 1 лише тоді, коли її не тримає жоден пристрій'),
    ('$C_b$', 'Сумарна ємність проводів, доріжок і виводів; стандарт допускає до 400 пФ для режимів 100 і 400 кГц'),
    ('$t_r$', 'Час наростання від $0{,}3U_{DD}$ до $0{,}7U_{DD}$')]))
n.md(r'''
Коли датчиків багато, чотири проводи SPI і окремий CS на кожен пристрій стають незручними. Шина **I²C** обходиться двома проводами на всіх. Адреса передається самими даними, а кожен байт підтверджується.

Щоб кілька пристроїв могли керувати одним проводом без короткого замикання, усі виходи мають **відкритий стік**. Транзистор лише притягує лінію до GND. Логічну 1 створює резистор, під'єднаний до живлення. Якщо один пристрій відпустив лінію, а інший тримає, на ній буде 0, і жоден вихід не перевантажується. На цьому тримається весь протокол: підтвердження, розтягування такту, арбітраж кількох ведучих.
''')
n.code(r'''
with schemdraw.Drawing(fontsize=11, unit=2) as d:
    W = 13.4; ys, yc = 4.2, 3.2
    d.add(elm.Line(color=ORANGE).endpoints((0, ys), (W, ys))); d.add(elm.Line(color=VIOLET).endpoints((0, yc), (W, yc)))
    d.add(elm.Label().at((-.6, ys - .12)).label('SDA', color=ORANGE)); d.add(elm.Label().at((-.6, yc - .12)).label('SCL', color=VIOLET))
    d.add(elm.Line().endpoints((.8, 7), (2.6, 7))); d.add(elm.Vdd().at((1.7, 7)).label('3,3 В'))
    d.add(elm.Resistor().endpoints((.8, 7), (.8, ys)).label('$R_p$', loc='top')); d.add(elm.Resistor().endpoints((2.6, 7), (2.6, ys + .2)).label('$R_p$', loc='bottom')); d.add(elm.Line().endpoints((2.6, ys + .2), (2.6, yc))); d.add(elm.Dot(color=ORANGE).at((.8, ys))); d.add(elm.Dot(color=VIOLET).at((2.6, yc)))
    for x, nm in ((5, 'STM32G431\nPB9, PB8'), (8.5, 'Датчик\n0x48'), (12, "Пам'ять\n0x50")):
        d.add(elm.Line().endpoints((x - .6, ys), (x - .6, 1.6))); d.add(elm.Line().endpoints((x + .6, yc), (x + .6, 1.6))); d.add(elm.Dot(color=ORANGE).at((x - .6, ys))); d.add(elm.Dot(color=VIOLET).at((x + .6, yc)))
        d.add(flow.Box(w=2.9, h=1.6).at((x, 1.6)).anchor('N').label(nm))
''')
n.md(r'''
Плата за простоту — повільне наростання. Коли транзистор закривається, ємність шини $C_b$ заряджається через $R_p$ за експонентою. Час від $0{,}3U_{DD}$ до $0{,}7U_{DD}$ становить

$$t_r = R_pC_b\ln\frac{0{,}7}{0{,}3} = 0{,}8473\,R_pC_b .$$

Стандарт (UM10204) обмежує $t_r$: 1000 нс для 100 кГц, 300 нс для 400 кГц. Звідси **верхня** межа опору. **Нижню** задає вихідний транзистор: при струмі 3 мА напруга низького рівня має бути не більшою ніж 0,4 В:

$$R_{p,max} = \frac{t_r}{0{,}8473\,C_b}, \qquad R_{p,min} = \frac{U_{DD} - U_{OL}}{I_{OL}} = \frac{3{,}3 - 0{,}4}{3\ \text{мА}} = 967\ \text{Ом}.$$

**Приклад 2.** Шина 400 кГц, $C_b = 100$ пФ. $R_{p,max} = 300\cdot10^{-9}/(0{,}8473\cdot100\cdot10^{-12}) = 3{,}54$ кОм. Обираємо 2,2 кОм: тоді $t_r = 186$ нс, а струм при низькому рівні $3{,}3/2{,}2 = 1{,}5$ мА. Популярні 4,7 кОм тут не підійдуть, але для 100 кГц вони годяться аж до 251 пФ.

Внутрішні підтягувальні резистори STM32 (за DS12589 від 25 до 55 кОм) для I²C заслабкі: навіть при 50 пФ і 40 кОм $t_r = 1{,}7$ мкс.

### 🔬 Підтягувальний резистор <a class="anchor" id="demo-pullup"></a>

Підберіть опір для кожної швидкості. Зверніть увагу, як за великого $R_pC_b$ сигнал SCL перетворюється на «пилку» і не дотягує до порога.
''')
n.code(r'''
def pullup_demo(Rp=4.7, Cb=100, mode='400 кГц'):
    tr_max, tlow, thigh = {'100 кГц': (1000e-9, 5e-6, 5e-6), '400 кГц': (300e-9, 1.5e-6, 1e-6)}[mode]; R, C, U = Rp*1e3, Cb*1e-12, 3.3
    tt = np.linspace(0, 2*(tlow + thigh), 3000); u = np.zeros_like(tt); UL = U*40/(R + 40); v = UL; dt = tt[1]
    for i, x in enumerate(tt):
        low = x % (tlow + thigh) < tlow; v += ((UL if low else U) - v)*(1 - math.exp(-dt/((40 if low else R)*C))); u[i] = v
    tr = .8473*R*C; Rmax, Rmin = tr_max/(.8473*C), 2.9/3e-3
    fig, ax = plt.subplots(figsize=(10, 3.4)); ax.plot(tt*1e6, u, color=VIOLET, label='SCL'); ax.axhline(.7*U, color=GREEN, ls='--', lw=1.2, label='$0{,}7U_{DD}$'); ax.axhline(.3*U, color=RED, ls='--', lw=1.2, label='$0{,}3U_{DD}$')
    ax.set_ylim(-.2, 4.6); ax.set_xlabel('Час, мкс'); ax.set_ylabel('u, В'); ax.legend(loc='upper right', ncol=3); ax.set_title(f'$R_p$ = {Rp:g} кОм, $C_b$ = {Cb} пФ, {mode}'); plt.tight_layout(); plt.show()
    verdict = '⚠️ опору, що задовольняє обидві умови, немає: зменште ємність' if Rmin > Rmax else '⚠️ замалий: завеликий струм' if R < Rmin else '⚠️ завеликий: повільний фронт' if R > Rmax else '✅ підходить'
    print(f'tr = {tr*1e9:.0f} нс (дозволено {tr_max*1e9:.0f});  допустимі опори {Rmin/1e3:.2f}…{Rmax/1e3:.2f} кОм →', verdict)

interact(pullup_demo, Rp=widgets.Dropdown(options=[.68, 1, 1.5, 2.2, 3.3, 4.7, 10, 40], value=4.7, description='Rp, кОм'),
         Cb=widgets.IntSlider(value=100, min=20, max=400, step=10, description='Cb, пФ', continuous_update=False),
         mode=widgets.Dropdown(options=['100 кГц', '400 кГц'], value='400 кГц', description='Швидкість'));
''')
n.md(n.box('mistake', 'зайві та відсутні резистори', r'''
Готові модулі датчиків часто мають власні резистори 4,7 або 10 кОм. П'ять модулів з 4,7 кОм паралельно дають 940 Ом: це вже менше за допустиме, і частина мікросхем не зможе надійно сформувати 0. І навпаки, «гола» мікросхема без резисторів не працюватиме взагалі: лінія ніколи не стане 1. Перевіряйте опір мультиметром між SDA і 3,3 В при вимкненому живленні.
'''))

# ================================================================= 5. протокол I2C
n.md('---\n\n' + n.section('Шина I²C: протокол', 'i2c-proto', 1) + '\n\n' + n.goals([
    'Читати діаграму обміну I²C: СТАРТ, адреса, напрям, підтвердження, СТОП',
    'Читати й записувати регістри датчика функціями HAL',
    'Правильно перетворювати двобайтове значення зі знаком']) + n.concepts([
    ('СТАРТ / СТОП', 'Зміна SDA **під час** SCL = 1: спад — СТАРТ, наростання — СТОП; для звичайних бітів SDA в цей час сталий'),
    ('Адреса', '7 бітів, за якими ведений упізнає звернення; восьмий біт задає напрям: 0 — запис, 1 — читання'),
    ('ACK / NACK', 'Дев\'ятий такт: приймач притягує SDA до 0 (підтвердження) або не чіпає (відмова)'),
    ('Повторний СТАРТ', 'Новий СТАРТ без СТОП: змінює напрям, не віддаючи шину іншим'),
    ('Розтягування такту (clock stretching)', 'Ведений тримає SCL = 0, поки не підготує дані; ведучий чекає'),
    ('Покажчик регістра', 'Перший записаний байт, що задає, до якого регістра звертаємося')]))
n.md(r'''
Більшість датчиків влаштовано однаково: усередині є набір регістрів, а доступ до них відбувається у два кроки. **Запис**: адреса пристрою, номер регістра, дані. **Читання**: адреса із записом, номер регістра, повторний СТАРТ, адреса з читанням, дані. Останній байт ведучий не підтверджує (NACK), і це знак веденому «досить».

Візьмемо датчик температури TMP102 (Texas Instruments). З його документації:

* адреса 0x48, якщо вивід ADD0 з'єднано з GND (ще можливі 0x49, 0x4A, 0x4B);
* регістр 0x00 — температура, 0x01 — конфігурація (після ввімкнення 0x60A0), 0x02 і 0x03 — пороги;
* результат 12-бітовий, вирівняний **ліворуч** у двох байтах, старший байт перший, ціна молодшого розряду 0,0625 °C, від'ємні значення — у доповняльному коді.
''')
n.code(r'''
i2c_wave([('S', 0x48, 0, True), ('W', 0x00, True), ('S', 0x48, 1, True), ('R', 0x19, True), ('R', 0x80, False), ('P',)],
         'Читання температури: 0x1980 → 0x198 = 408 → 25,5 °C. Синім позначено, коли SDA веде МК, помаранчевим — датчик')
''')
n.md(r'''
### Швидкість шини: регістр TIMINGR

У STM32G4 швидкість I²C задає регістр `TIMINGR`: тривалість низького та високого рівнів SCL у тактах, а також затримки SDA. Замість підбирати його навмання, беруть приклад з RM0440 або значення, яке обчислює CubeMX. Для частоти тактування 16 МГц (HSI16) таблиця 360 дає:

| | PRESC | SCLDEL | SDADEL | SCLH | SCLL | TIMINGR |
|---|---|---|---|---|---|---|
| 100 кГц | 3 | 4 | 2 | 0x0F | 0x13 | 0x30420F13 |
| 400 кГц | 1 | 3 | 2 | 0x03 | 0x09 | 0x10320309 |

Для 100 кГц: $t_{SCLL} = 20\cdot250$ нс $= 5$ мкс, $t_{SCLH} = 16\cdot250$ нс $= 4$ мкс. Решту до 10 мкс додають внутрішня синхронізація SCL і фронти. Тактувати I²C від HSI16 зручно ще й тому, що значення не залежить від частоти ядра.
''')
n.code(r'''
register_map('I2C1.TIMINGR', 0x30420F13); plt.show()
''')
n.md(r'''
### ⚙️ Датчик температури TMP102 <a class="anchor" id="fw-tmp"></a>

Функції HAL приймають адресу, **зсунуту ліворуч на один біт** (`0x48 << 1`). `HAL_I2C_Mem_Read()` виконує всю послідовність з діаграми. Для порівняння програма обчислює температуру двома способами: з урахуванням знака і без нього.
''')
n.code(r'''
class RegDevice:
    """Ведений I²C з чотирма 16-бітовими регістрами й покажчиком, старший байт перший."""
    def __init__(self, regs): self.r, self.p, self.k = dict(regs), 0, 0
    def start(self, rnw): self.k = 0
    def write(self, b):
        if self.k == 0: self.p = b & 3
        elif self.k <= 2: s = 8*(2 - self.k); self.r[self.p] = self.r[self.p] & ~(255 << s) | b << s
        self.k += 1; return self.k <= 3                             # False → NACK
    def read(self): v = self.value(self.p) >> (0 if self.k & 1 else 8) & 255; self.k += 1; return v
    def value(self, p): return self.r[p]

class TMP102(RegDevice):
    def __init__(self, temp): super().__init__({0: 0, 1: 0x60A0, 2: 0x4B00, 3: 0x5000}); self.temp = temp
    def value(self, p): return (round(self.temp()/0.0625) & 0xFFF) << 4 if p == 0 else self.r[p]
''', hidden=False)
I2C_INIT = r'''
static I2C_HandleTypeDef hi2c1;

static void i2c1_init(void)
{
    GPIO_InitTypeDef gpio = {0};
    RCC_PeriphCLKInitTypeDef clk = {0};
    clk.PeriphClockSelection = RCC_PERIPHCLK_I2C1;
    clk.I2c1ClockSelection = RCC_I2C1CLKSOURCE_HSI;      /* 16 МГц незалежно від частоти ядра */
    if (HAL_RCCEx_PeriphCLKConfig(&clk) != HAL_OK) Error_Handler();

    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_I2C1_CLK_ENABLE();
    gpio.Pin = GPIO_PIN_8 | GPIO_PIN_9;                  /* SCL, SDA */
    gpio.Mode = GPIO_MODE_AF_OD;                         /* відкритий стік обов'язковий */
    gpio.Alternate = GPIO_AF4_I2C1;
    HAL_GPIO_Init(GPIOB, &gpio);

    hi2c1.Instance = I2C1;
    hi2c1.Init.Timing = 0x30420F13;                      /* 100 кГц, RM0440, таблиця 360 */
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
}
'''
n.c('tmp', '#include "course.h"\n#include <stdio.h>\n#define TMP102 (0x48u << 1)                              /* HAL очікує адресу, зсунуту на 1 біт */\n' + I2C_INIT + r'''
int main(void)
{
    uint8_t b[2];
    HAL_Init(); clock_170mhz(); console_init(115200);
    i2c1_init();
    if (HAL_I2C_Mem_Read(&hi2c1, TMP102, 0x01, I2C_MEMADD_SIZE_8BIT, b, 2, 10) == HAL_OK)
        printf("config %02X%02X\r\n", b[0], b[1]);
    while (1) {
        if (HAL_I2C_Mem_Read(&hi2c1, TMP102, 0x00, I2C_MEMADD_SIZE_8BIT, b, 2, 10) == HAL_OK) {
            int raw = (int16_t)(b[0] << 8 | b[1]) >> 4;            /* знак зберігається */
            int bad = (b[0] << 8 | b[1]) >> 4;                     /* помилка: знак утрачено */
            printf("%d mC (without sign %d mC)\r\n", raw * 125 / 2, bad * 125 / 2);
        }
        HAL_Delay(5);
    }
}
''', 'hal')
n.code(r'''
temps = [25.5, 0.0625, -0.5, -25.0]
mcu = Board(fw['tmp']); done = lambda: sum(x[1] == 'P' for x in mcu.i2c_log)       # скільки читань завершено
mcu.i2c_attach(TMP102(lambda: temps[min(max(done() - 1, 0), 3)]), 0x48); mcu.run(ms=36)
print(mcu.uart_text())
S = [t for t, k, *_ in mcu.i2c_log if k == 'S']; W = [t for t, k, *_ in mcu.i2c_log if k == 'W']
compare([('тривалість біта t_SCLL + t_SCLH', 9.0, (W[0] - S[0])/10*1e6, 'мкс')])
end = [t for t, k, *_ in mcu.i2c_log if k == 'P']; i2c_wave(bus_log(mcu, end[3] + 1e-6, end[4]), 'З журналу емулятора: читання −25 °C (0xE700)')
''', hidden=False)
n.md(r'''
Поки температура додатна, обидва способи збігаються, тому помилку легко пропустити на столі й виявити взимку. Тривалість біта в моделі дорівнює лише $t_{SCLL}+t_{SCLH}$, без синхронізації та фронтів, тож на реальній платі біт триватиме близько 10 мкс. Розтягування такту емулятор також не відтворює.

Справжній TMP102 після ввімкнення оновлює результат чотири рази на секунду, тому читати його частіше немає сенсу: одержите те саме число.
''')
n.questions('електрична частина і протокол I²C', [
    ('Чому SDA не можна змінювати, поки SCL = 1?', 'Така зміна означає СТАРТ або СТОП. Дані змінюють лише при SCL = 0, а читають при SCL = 1.'),
    ('Скільки тактів SCL потрібно, щоб прочитати 16-бітовий регістр?', 'Адреса із записом, номер регістра, адреса з читанням, два байти даних — 5 байтів по 9 тактів, тобто 45 тактів та ще СТАРТ, повторний СТАРТ і СТОП. На 100 кГц це близько 0,5 мс.'),
    ('Хто формує підтвердження під час читання даних?', 'Приймач, тобто ведучий. Після останнього потрібного байта він дає NACK, щоб ведений відпустив SDA, і тоді формує СТОП.'),
    ('В інструкції до модуля вказано «адреса 0x90». Яку адресу має TMP102 насправді?', '0x90 — це 8-бітовий запис разом з бітом напряму: 0x90 >> 1 = 0x48. Завжди з\'ясовуйте, 7- чи 8-бітову форму подано.')])

# ================================================================= 6. помилки
n.md('---\n\n' + n.section('Коли щось пішло не так', 'errors', 1) + '\n\n' + n.goals([
    'Знаходити пристрої на шині сканером',
    'Обробляти NACK і таймаути так, щоб прошивка продовжувала працювати',
    'Відновлювати шину, на якій ведений утримує SDA']) + n.concepts([
    ('Сканер шини', 'Програма, що звертається до кожної адреси й записує, хто відповів ACK'),
    ('AF (acknowledge failure)', 'Помилка HAL: пристрій не підтвердив адресу або байт'),
    ('Таймаут', 'Найбільший час очікування, після якого операцію вважають невдалою'),
    ('Зависла шина', 'SDA утримується в 0, СТАРТ і СТОП сформувати неможливо')]))
n.md(r'''
### ⚙️ Сканер шини <a class="anchor" id="fw-scan"></a>

Перша програма для нової плати: звернутися до всіх адрес і подивитися, хто відповість. Адреси 0x00–0x07 і 0x78–0x7F стандарт резервує, тому їх пропускаємо. Функція `i2c1_init()` — та сама, що й у попередньому прикладі.
''')
n.c('scan', '#include "course.h"\n#include <stdio.h>\n' + I2C_INIT + r'''
int main(void)
{
    int found = 0;
    HAL_Init(); clock_170mhz(); console_init(115200);
    i2c1_init();
    for (uint16_t a = 0x08; a <= 0x77; a++) {
        if (HAL_I2C_IsDeviceReady(&hi2c1, (uint16_t)(a << 1), 1, 2) == HAL_OK) {
            printf("0x%02X\r\n", a);
            found++;
        }
    }
    printf("found %d\r\n", found);
    while (1) __WFI();
}
''', 'hal')
n.code(r'''
mcu = Board(fw['scan']); mcu.i2c_attach(TMP102(lambda: 20), 0x48).i2c_attach(TMP102(lambda: 21), 0x4A).i2c_attach(RegDevice({0: 0, 1: 0, 2: 0, 3: 0}), 0x50); mcu.run(ms=25)
ack = {v for t, k, v, rnw, a in mcu.i2c_log if k == 'S' and a}; asked = {v for t, k, v, *_ in mcu.i2c_log if k == 'S'}
print(mcu.uart_text() + '\nКарта за журналом шини:\n     ' + ' '.join(f'_{i:X}' for i in range(16)))
for r in range(8): print(f'  {r}_ ' + ' '.join(f'{r*16+i:02X}' if r*16 + i in ack else '··' if r*16 + i in asked else '  ' for i in range(16)))
''', hidden=False)
n.md(r'''
### ⚙️ Датчик від'єднали <a class="anchor" id="fw-lost"></a>

У реальному приладі контакт може зникнути під час роботи. Погана прошивка в цей момент або зависає в нескінченному циклі, або продовжує показувати старе значення. Правило: **кожне звернення повертає результат, і програма на нього реагує**. Нижче драйвер розрізняє відмову пристрою (AF) та інші помилки, після трьох невдач оголошує датчик втраченим, а потім сам помічає його повернення.
''')
n.c('lost', '#include "course.h"\n#include <stdio.h>\n' + I2C_INIT + r'''
/* Температура в міліградусах; 0 — успіх, інакше код помилки HAL. */
static uint32_t tmp102_read(int32_t *mdeg)
{
    uint8_t b[2];
    if (HAL_I2C_Mem_Read(&hi2c1, 0x48 << 1, 0, I2C_MEMADD_SIZE_8BIT, b, 2, 5) != HAL_OK)
        return HAL_I2C_GetError(&hi2c1);
    *mdeg = ((int16_t)(b[0] << 8 | b[1]) >> 4) * 125 / 2;
    return 0;
}

int main(void)
{
    int failures = 0;
    HAL_Init(); clock_170mhz(); console_init(115200);
    i2c1_init();
    while (1) {
        int32_t t = 0;
        uint32_t err = tmp102_read(&t);
        if (!err) {
            if (failures >= 3) printf("sensor is back\r\n");
            failures = 0;
            printf("%ld mC\r\n", (long)t);
        } else if (failures < 3) {
            printf("error %s\r\n", err & HAL_I2C_ERROR_AF ? "NACK" : "bus");
            if (++failures == 3) printf("sensor lost\r\n");     /* одне повідомлення, а не потік */
        }
        HAL_Delay(4);
    }
}
''', 'hal')
n.code(r'''
mcu = Board(fw['lost']); dev = TMP102(lambda: 22.5); mcu.i2c_attach(dev, 0x48)
mcu.at(12e-3, lambda: mcu.i2c.pop(('I2C1', 0x48)))              # контакт зник
mcu.at(42e-3, lambda: mcu.i2c_attach(dev, 0x48))                # і з'явився знову
mcu.run(ms=55); t = [x[0] for x in mcu.uart_tx['USART2']]; start = 0
for ln in mcu.uart_bytes().split(b'\r\n')[:-1]: print(f'{t[start]*1e3:6.1f} мс  {ln.decode()}'); start += len(ln) + 2
''', hidden=False)
n.md(r'''
Таймаут у виклику HAL теж важливий. Значення `HAL_MAX_DELAY` означає «чекати вічно»: одна несправність на шині зупинить усю програму. Обирайте таймаут у кілька разів більший за нормальну тривалість обміну (тут 0,5 мс, таймаут 5 мс).

### ⚙️ Відновлення завислої шини <a class="anchor" id="fw-stuck"></a>

Неприємна ситуація: МК скинувся посеред читання. Датчик про це не знає, він саме видає біт 0 і чекає наступного такту SCL. Лінія SDA утримується в 0, тож новий СТАРТ неможливий, і перезапуск програми не допомагає. Стандарт UM10204 (розділ 3.1.16) радить подати **дев'ять тактів SCL**: ведений видасть решту бітів, у такті підтвердження побачить NACK (SDA ніхто не притягує) і відпустить лінію. Після цього формують СТОП.

Виводи на цей час переводять у звичайний GPIO з відкритим стоком. Процедуру викликають під час кожного запуску, до ініціалізації I²C.
''')
n.c('stuck', '#include "course.h"\n#include <stdio.h>\n' + I2C_INIT + r'''
#define SCL_PIN GPIO_PIN_8
#define SDA_PIN GPIO_PIN_9

static void delay_us(uint32_t us)
{
    uint32_t t = DWT->CYCCNT, n = us * (SystemCoreClock / 1000000u);
    while (DWT->CYCCNT - t < n) { }
}

/* Повертає кількість поданих тактів або -1, якщо SDA так і не звільнилася. */
static int i2c_bus_recover(void)
{
    GPIO_InitTypeDef gpio = {0};
    int clocks = 0;
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    __HAL_RCC_GPIOB_CLK_ENABLE();
    HAL_GPIO_WritePin(GPIOB, SCL_PIN | SDA_PIN, GPIO_PIN_SET);     /* відпустити обидві лінії */
    gpio.Pin = SCL_PIN | SDA_PIN;
    gpio.Mode = GPIO_MODE_OUTPUT_OD;
    HAL_GPIO_Init(GPIOB, &gpio);
    delay_us(5);
    while (HAL_GPIO_ReadPin(GPIOB, SDA_PIN) == GPIO_PIN_RESET && clocks < 9) {
        HAL_GPIO_WritePin(GPIOB, SCL_PIN, GPIO_PIN_RESET); delay_us(5);
        HAL_GPIO_WritePin(GPIOB, SCL_PIN, GPIO_PIN_SET);   delay_us(5);
        clocks++;
    }
    if (HAL_GPIO_ReadPin(GPIOB, SDA_PIN) == GPIO_PIN_RESET) return -1;
    HAL_GPIO_WritePin(GPIOB, SCL_PIN, GPIO_PIN_RESET); delay_us(5);    /* СТОП: SDA 0 -> 1 при SCL = 1 */
    HAL_GPIO_WritePin(GPIOB, SDA_PIN, GPIO_PIN_RESET); delay_us(5);
    HAL_GPIO_WritePin(GPIOB, SCL_PIN, GPIO_PIN_SET);   delay_us(5);
    HAL_GPIO_WritePin(GPIOB, SDA_PIN, GPIO_PIN_SET);   delay_us(5);
    return clocks;
}

int main(void)
{
    HAL_Init(); clock_170mhz(); console_init(115200);
    int clocks = i2c_bus_recover();
    printf("recover: %d\r\n", clocks);
    if (clocks >= 0) {
        i2c1_init();                                               /* PB8, PB9 знову належать I2C1 */
        printf("ready: %d\r\n", HAL_I2C_IsDeviceReady(&hi2c1, 0x48 << 1, 1, 5) == HAL_OK);
    }
    while (1) __WFI();
}
''', 'hal')
n.code(r'''
def stuck_slave(mcu, need):
    """Ведений тримає SDA = 0, доки не отримає need спадів SCL."""
    mcu.drive('PB8', 1); mcu.drive('PB9', 0)                       # PB8 підтягнуто до 1, PB9 утримує датчик
    def look():
        if len(mcu.edges('PB8', rising=False)) >= need: mcu.drive('PB9', 1)
        elif mcu.t < 1e-3: mcu.at(mcu.t + 1e-6, look)
    mcu.at(1e-6, look)

for need, what in ((5, 'датчику бракувало 5 тактів'), (99, 'SDA замкнено на GND')):
    mcu = Board(fw['stuck']); mcu.i2c_attach(TMP102(lambda: 20), 0x48); stuck_slave(mcu, need); mcu.run(ms=5); print(f'{what}:', ', '.join(mcu.uart_text().split('\n')[:-1]))
    if need == 5: t0 = mcu.edges('PB8', rising=False)[0]; scope(mcu, ['PB8', 'PB9'], t0=t0 - 15e-6, t1=t0 + 80e-6, names={'PB8': 'SCL (PB8)', 'PB9': 'SDA (PB9)'}, title="Відновлення: такти SCL, датчик відпускає SDA, потім СТОП"); plt.show()
''', hidden=False)
n.md(r'''
У першому випадку вистачило п'яти тактів, після СТОП шина вільна. У другому SDA замкнено назавжди, і функція чесно повертає −1. Тоді лишається вимкнути живлення датчика (якщо схема це дозволяє) або повідомити про несправність.
''')
n.md(n.box('mistake', 'PB8 — це ще й BOOT0', r'''
Вивід PB8 на STM32G431 поєднано з функцією BOOT0. Після скидання МК може прочитати його рівень, щоб вирішити, звідки запускатися. Підтягувальний резистор шини I²C тримає PB8 = 1, тому МК здатен запуститися в системний завантажувач замість вашої програми. Ознака: зі зневаджувачем працює, а після вмикання живлення — ні. Поведінку визначають біти nSWBOOT0 і nBOOT0 у байтах конфігурації (option bytes, RM0440). Перевірте їх у STM32CubeProgrammer або використайте для I2C1_SCL вивід PA15.
'''))
n.questions('помилки на шині', [
    ('Сканер не знайшов жодного пристрою. Які три речі перевірити спершу?', 'Напруги на SDA і SCL у спокої (мають бути 3,3 В, інакше бракує резисторів або є замикання), живлення та GND датчика, чи не переплутано SDA і SCL.'),
    ('Чому одне повідомлення «sensor lost» краще за повідомлення під час кожного опитування?', 'Потік однакових рядків займає лінію та ховає інші події. Повідомляють про зміну стану, а поточний стан доступний за запитом.'),
    ('Скільки часу триватиме відновлення дев\'ятьма тактами по 10 мкс і чи варто робити його при кожному запуску?', 'Близько 0,1 мс разом із СТОП. Так: якщо SDA вже вільна, цикл не виконається жодного разу, і витрати мізерні.')])

# ================================================================= 7. порівняння
n.md('---\n\n' + n.section('Що обрати: SPI, I²C чи UART', 'choice', 1) + r'''

| Властивість | UART | SPI | I²C |
|---|---|---|---|
| Проводи даних (без GND) | 2 | 3 + CS на кожен пристрій | 2 на всіх |
| Тактування | немає, швидкості домовлені | SCK від ведучого | SCL від ведучого |
| Типові швидкості | 9,6 кбіт/с … кілька Мбіт/с | 1 … десятки Мбіт/с | 100, 400 кбіт/с, 1 Мбіт/с |
| Напрям | дуплекс | дуплекс | по черзі |
| Хто може почати | будь-хто | лише ведучий | ведучий (їх може бути кілька) |
| Підтвердження | немає | немає | ACK після кожного байта |
| Кількість пристроїв | 2 | скільки вистачить CS | до 112 адрес, обмежує ємність |
| Де доречний | ПК, радіомодеми, GNSS | радіотрансивери, дисплеї, АЦП, пам'ять | датчики, годинники, EEPROM |

Скільки триває читання $N$ байтів регістрів? Для SPI потрібен ще байт адреси, для I²C — три службові байти по 9 тактів та умови СТАРТ/СТОП:

$$t_{SPI} = \frac{8(N+1)}{f_{SCK}}, \qquad t_{I^2C} \approx \frac{9(N+3) + 3}{f_{SCL}}.$$
''')
n.code(r'''
N = np.unique(np.round(np.logspace(0, 3, 40)).astype(int)); fig, ax = plt.subplots(figsize=(10.5, 4.4))
for y, s, c, k in (((9*(N + 3) + 3)/100e3, 'I²C 100 кГц', RED, 1.4), (10*(N + 1)/115200, 'UART 115200 бод', GRAY, .7), ((9*(N + 3) + 3)/400e3, 'I²C 400 кГц', ORANGE, 1), (8*(N + 1)/5.3125e6, 'SPI 5,3 МГц', BLUE, 1)):
    ax.loglog(N, y*1e3, color=c); ax.text(1080, y[-1]*1e3*k, s, color=c, va='center', fontsize=10)
ax.axvline(6, color=GREEN, ls=':', lw=1.5); ax.text(6.6, 35, '6 байтів:\nтри осі акселерометра', fontsize=9, color=GREEN, va='center'); ax.set_xlim(1, 1000); ax.set_xlabel('Кількість байтів даних'); ax.set_ylabel('Час, мс'); ax.set_title('Тривалість читання (лише лінія)'); plt.tight_layout(); plt.show()
print(f'6 байтів: I²C 400 кГц — {(9*9 + 3)/400e3*1e6:.0f} мкс, SPI 5,3 МГц — {8*7/5.3125e6*1e6:.1f} мкс')
''')
n.md(n.box('practice', 'послідовність під\'єднання нової мікросхеми', r'''
1. Знайти в документації живлення, рівні, протокол доступу, адресу або режим SPI, найбільшу частоту.
2. Перевірити монтаж мультиметром, для I²C — рівень 1 на обох лініях.
3. Прочитати регістр з відомим значенням (версія, ідентифікатор, конфігурація після скидання) на **низькій** швидкості.
4. Записати щось у регістр, доступний для запису, і прочитати назад.
5. Лише тепер писати драйвер, перевіряти його на комп'ютері та підвищувати швидкість.
6. Коли не працює, дивитися на лінії логічним аналізатором: він одразу показує, чи є ACK і чи збігаються байти.
'''))
n.questions('вибір інтерфейсу', [
    ('Радіотрансивер LoRa передає в середньому 12 байтів за секунду. Навіщо йому SPI, а не I²C?', 'Важлива не середня, а миттєва швидкість: буфер потрібно швидко заповнити й вичитати, а налаштування виконати за мікросекунди між прийманням і передаванням. Крім того, лінії I²C споживають струм через резистори щоразу, коли на них 0.'),
    ('П\'ять однакових датчиків мають одну фіксовану адресу I²C. Що робити?', 'Рознести їх на різні блоки I²C, використати комутатор шини (наприклад, TCA9548A), вмикати живлення по черзі або обрати версію з SPI.'),
    ('Чому довгий кабель краще підходить UART через RS-485, ніж I²C?', 'I²C обмежений ємністю 400 пФ і рівнями відносно GND, а завада на SCL дає зайвий такт. RS-485 диференціальний і розрахований на довгу узгоджену лінію.')])

# ================================================================= задачі
n.md('---\n\n' + n.section('Задачі', 'problems', 1))
n.problems('SPI та I²C', [
    (r'АЦП з SPI видає 16-бітовий відлік за одну транзакцію з двох байтів. Частота SCK 10,6 МГц, програмні витрати на транзакцію 1 мкс, пауза CS = 1 не менша за 0,5 мкс. Знайти найбільшу частоту дискретизації. Чи вистачить її для сигналу зі смугою 100 кГц?',
     r'''Лінія: $16/10{,}6 = 1{,}51$ мкс. Разом $1{,}51 + 1 + 0{,}5 = 3{,}01$ мкс, тобто близько 332 тисяч відліків за секунду.
>
> За теоремою Котельникова для смуги 100 кГц потрібно понад 200 тисяч відліків за секунду, запас 1,66 раза. Цього вистачить, якщо фільтр перед АЦП достатньо крутий.'''),
    (r'На шині I²C 100 кГц є 6 пристроїв по 10 пФ і 80 см проводу з погонною ємністю 1 пФ/см. Обрати опір $R_p$ з ряду 1; 2,2; 4,7; 10 кОм при $U_{DD} = 3{,}3$ В.',
     r'''$C_b = 6\cdot10 + 80 = 140$ пФ. $R_{p,max} = 1000\cdot10^{-9}/(0{,}8473\cdot140\cdot10^{-12}) = 8{,}43$ кОм, $R_{p,min} = 967$ Ом.
>
> Підходять 1; 2,2 і 4,7 кОм. Обираємо **4,7 кОм**: найменше споживання, $t_r = 0{,}8473\cdot4700\cdot140\cdot10^{-12} = 558$ нс < 1000 нс.'''),
    (r'Обчислити вміст регістрів RegFrf SX1278 для 433,175 МГц і похибку округлення.',
     r'''$Frf = 433\,175\,000/61{,}03515625 = 7\,097\,139{,}2 \to 7\,097\,139 = \text{0x6C4B33}$. Регістри: 6C, 4B, 33.
>
> Фактична частота $7\,097\,139\cdot61{,}03515625 = 433\,174\,987{,}8$ Гц, похибка $-12{,}2$ Гц.'''),
    (r'TMP102 повернув байти 0xFF і 0xE0. Яка температура? Яке значення дасть програма, що не враховує знак?',
     r'''Слово 0xFFE0, арифметичний зсув праворуч на 4 дає 0xFFFE $= -2$. Температура $-2\cdot0{,}0625 = -0{,}125$ °C.
>
> Без знака: 0xFFE = 4094, тобто $4094\cdot0{,}0625 = 255{,}9$ °C. Такий стрибок біля нуля — типова ознака втраченого знака.'''),
    ("Після оновлення прошивки драйвер SPI-пам'яті «інколи» не виконує команду дозволу запису. У новій версії CS піднімають одразу після `HAL_SPI_Transmit_DMA()`. Пояснити і виправити.",
     r'''`HAL_SPI_Transmit_DMA()` лише запускає передавання й повертається. CS піднімається, коли біти ще йдуть, і мікросхема відкидає обрізану команду. «Інколи» означає, що результат залежить від того, наскільки швидко ядро дійшло до наступного рядка.
>
> Виправлення: піднімати CS у `HAL_SPI_TxCpltCallback()` (HAL викликає його після завершення передавання) або для однобайтової команди використати `HAL_SPI_Transmit()` з очікуванням: на частотах у мегагерци він триває мікросекунди.''')])

n.finish('SPI та I²C', r'''
* SPI — обмін зсувними регістрами за тактом ведучого. Спад CS починає транзакцію, наростання завершує. Ознаки «ніхто не під'єднаний» немає, тому спершу читають регістр з відомим значенням.
* Режим SPI задають CPOL (рівень спокою) і CPHA (номер фронту відліку). У режимах 0 і 3 дані читають за наростанням SCK.
* CS піднімають після `BSY = 0`, а не за `TXE`. На високих частотах помітний внесок програми; для потоків потрібен DMA.
* Документацію читають у порядку: протокол доступу, регістр ідентифікатора, карта регістрів, формули, обмеження на послідовність дій. Після запису важливих налаштувань їх читають назад.
* I²C має виходи з відкритим стоком. Опір підтягування обмежено знизу струмом 3 мА, а згори — часом наростання $0{,}8473R_pC_b$.
* Обмін I²C: СТАРТ, адреса з напрямом, байти з ACK, повторний СТАРТ для читання, СТОП. HAL очікує адресу, зсунуту на один біт.
* Кожне звернення до шини перевіряють і обмежують таймаутом. Завислу шину відновлюють дев'ятьма тактами SCL.
* Драйвер, що отримує функції обміну ззовні, працює на будь-якому МК і перевіряється на комп'ютері.

**Далі.** У Лекції 12 перейдемо до аналогових сигналів: АЦП, ЦАП і прямого доступу до пам'яті, який знімає з ядра перенесення даних.
''', ['NXP Semiconductors. UM10204: I²C-bus specification and user manual.', 'Semtech. SX1276/77/78/79 — 137 MHz to 1020 MHz Low Power Long Range Transceiver. Datasheet.', 'Texas Instruments. SBOS397: TMP102 Low-Power Digital Temperature Sensor. Datasheet.'])
print(n.save())

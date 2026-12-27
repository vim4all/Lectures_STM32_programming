from nbgen import *
SRC = open(os.path.join(REPO, 'firmware/labs/lab3/main.c'), encoding='utf-8').read()
nb = Lab('3')
nb.header(['Навчитися налаштовувати USART мікроконтролера й обчислювати похибку швидкості',
           'Приймати дані в перериванні через кільцевий буфер',
           'Розробити текстовий протокол: команди, відповіді, повідомлення про помилки',
           'Додати керування з комп\'ютера до приладу з лабораторної роботи 2',
           'Перевірити розбір команд на комп\'ютері, а весь прилад — в емуляторі та на платі'])
nb.toc([(0, 'Короткі теоретичні відомості', 'theory'), (0, 'Обладнання та схема', 'hardware'), (0, 'Хід роботи', 'work'),
        (1, '1. Розрахунок швидкості', 'calc'), (1, '2. Розв\'язаний приклад: яскравість за командою', 'example'),
        (1, '3. Перевірка розбору на комп\'ютері', 'host'), (1, '4. 🔬 Термінал', 'terminal'), (1, '5. Осцилограма обміну', 'line'), (1, '6. Запуск на платі', 'board'),
        (0, 'Індивідуальні завдання', 'variants'), (0, 'Ваша програма та автоматична перевірка', 'my'),
        (0, 'Зміст звіту', 'report'), (0, 'Контрольні питання', 'control'), (0, 'Висновки', 'conclusions')])
nb.md('''
**Як виконувати роботу.** Прочитайте теорію, виконайте всі комірки (*Run → Run All Cells*) і розберіть приклад. Потім візьміть **свою програму з [лабораторної роботи 2](Лб2_Переривання_і_таймери.ipynb)** і додайте до неї команди свого варіанта. Номер варіанта той самий. Доведіть автоматичну перевірку до зелених позначок і запустіть код на платі. Теорія докладно — у [лекції 10](Лекція_10_UART.ipynb).
''')
nb.md(r'''
---
## Короткі теоретичні відомості <a class="anchor" id="theory"></a>

**Кадр 8N1** складається зі стартового біта (0), восьми бітів даних (молодший перший) і стопового біта (1). Один байт займає 10 бітів, тому $N$ байтів передаються за час

$$t = \frac{10N}{f_{бод}}. \qquad (1)$$

**Швидкість** задає регістр `BRR`. За 16-кратної передискретизації

$$BRR = \text{round}\!\left(\frac{f_{CK}}{f_{бод}}\right), \qquad \delta = \frac{f_{CK}}{BRR\cdot f_{бод}} - 1. \qquad (2)$$

Сумарна розбіжність швидкостей передавача і приймача не повинна перевищувати кількох відсотків.

**Чому потрібне переривання.** На 115200 бод новий байт надходить кожні 86,8 мкс, а в приймача є місце лише для одного готового байта. Якщо програма в цей час зайнята, наприклад передає довгу відповідь, байт утрачається і встановлюється прапорець `ORE`. Тому обробник переривання одразу перекладає байт у **кільцевий буфер**, а головний цикл забирає його звідти, коли матиме час. Обробник змінює лише `head`, головний цикл — лише `tail`, тож блокування не потрібні.

**Протокол цієї роботи**

| Правило | Пояснення |
|---|---|
| Команда — один рядок тексту | кінець рядка: `\r`, `\n` або обидва; порожній рядок не є командою і відповіді не має |
| Слова розділені пробілами | великі й малі літери розрізняються |
| На кожну команду рівно **один рядок** відповіді | закінчується `\r\n`; прийняті символи назад не надсилаємо (без «луни») |
| Команду виконано | `OK` або дані, наприклад `Level = 40, Fade = 5` |
| Команду не виконано | рядок, що починається з `ERROR`, далі причина; **стан приладу не змінюється** |
| Числа — цілі | `40x`, `4.5`, `-1`, число поза межами, зайве або пропущене слово — помилка |

Прилад має пережити будь-які вхідні дані: занадто довгий рядок не може вийти за межі масиву, а після нього наступна команда має виконатися як завжди.
''')
nb.setup(r'''
import re

# ---------- засоби перевірки лабораторної роботи ----------
def level_at(mcu, pin, t):
    return next((v for q, v in reversed(mcu.trace(pin)) if q <= t), 0)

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

def lines_since(mcu, n):
    """Рядки, які МК передав після перших n байтів."""
    return [s for s in mcu.uart_bytes()[n:].decode('utf-8', 'replace').replace('\r', '\n').split('\n') if s.strip()]

def ask(mcu, cmd, ms=40, end='\r'):
    """Надсилає команду, чекає ms мілісекунд і повертає список рядків відповіді; веде протокол у mcu.talk."""
    n = len(mcu.uart_bytes()); mcu.uart_send(cmd + end); mcu.run(ms=ms); r = lines_since(mcu, n)
    if not hasattr(mcu, 'talk'): mcu.talk = []
    mcu.talk.append((cmd, r)); return r

def report(items, mcu=None):
    """Друкує результати вимог [(текст, виконано), …]; повертає True, якщо виконано все."""
    extra = [(f'емулятор попереджає: {w}', False) for _, w in mcu.warnings] + [(f'аварія програми: {w}', False) for _, w in mcu.log] if mcu else []
    for s, ok in items + extra: print(('✅ ' if ok else '❌ ') + s)
    good = all(ok for _, ok in items + extra)
    print('\nУсі вимоги виконано.' if good else '\nЄ невиконані вимоги: порівняйте діалог із завданням.')
    return good
''')
nb.md('''
---
## Обладнання та схема <a class="anchor" id="hardware"></a>

Плата NUCLEO-G431RB, кабель USB і макет із [роботи 2](Лб2_Переривання_і_таймери.ipynb#hardware) **без змін**. Окремий перехідник USB–UART не потрібен: зневаджувач ST-LINK на платі створює на комп'ютері віртуальний послідовний порт.

| Призначення | Вивід МК | Функція |
|---|---|---|
| Передавач TX | PA2 | USART2_TX, AF7 |
| Приймач RX | PA3 | USART2_RX, AF7 |
| Кнопки, сервоприводи, світлодіоди, датчик | як у роботі 2 | див. таблицю роботи 2 |
''')
nb.code(r'''
with schemdraw.Drawing(fontsize=12, unit=2) as d:
    mcu_ = d.add(elm.Ic(pins=[elm.IcPin(name='PA2 TX', side='left', slot='2/2'), elm.IcPin(name='PA3 RX', side='left', slot='1/2'), elm.IcPin(name='таймери, GPIO', side='right', slot='1/1')], size=(5.4, 3)).at((9.4, 0)).label('STM32G431RB', loc='top'))
    st = d.add(elm.Ic(pins=[elm.IcPin(name='RX', side='right', slot='2/2'), elm.IcPin(name='TX', side='right', slot='1/2'), elm.IcPin(name='USB', side='left', slot='1/1')], size=(3, 3)).at((4, 0)).label('ST-LINK', loc='top'))
    M, S = mcu_.absanchors, st.absanchors
    d.add(elm.Arrow(color='#2563eb').endpoints(M['PA2 TX'], S['RX'])); d.add(elm.Arrow(color='#ea580c').endpoints(S['TX'], M['PA3 RX']))
    pc = d.add(flow.Box(w=2.8, h=1.6).at((-3, 1.5)).anchor('W').label("Комп'ютер:\nтермінал")); d.add(elm.Line(arrow='<->').endpoints(pc.E, S['USB']))
    dev = d.add(flow.Box(w=3.4, h=1.6).at((16.8, 1.5)).anchor('W').label('Макет\nроботи 2')); d.add(elm.Line(arrow='<->').endpoints(M['таймери, GPIO'], dev.W))
''')
nb.md('''
**Рис. 1.** З'єднання комп'ютера та МК. Лінії PA2 і PA3 між мікросхемами вже прокладено на платі.

> ⚠️ Не під'єднуйте нічого іншого до PA2 і PA3. Рівні COM-порту RS-232 (до ±15 В) пошкодять мікроконтролер.

---
## Хід роботи <a class="anchor" id="work"></a>

### 1. Розрахунок швидкості <a class="anchor" id="calc"></a>

Програми роботи 2 працюють від HSI16, тобто $f_{CK} = 16$ МГц. За формулою (2) для 115200 бод $BRR = 138{,}9 \\to 139$. Перевірте інші швидкості та знайдіть ту, для якої похибка найбільша.
''')
nb.code(r'''
print(f'{"Швидкість, бод":>15}{"BRR":>8}{"Фактично, бод":>16}{"Похибка":>10}{"Байт, мкс":>12}')
for b in (9600, 19200, 57600, 115200, 230400, 460800, 921600):
    brr = round(16e6/b); fr = 16e6/brr
    print(f'{b:>15}{brr:>8}{fr:>16.1f}{(fr/b - 1)*100:>+9.2f}%{10e6/fr:>12.2f}'.replace('.', ','))
''', hidden=False)
nb.md(r'''
### 2. Розв'язаний приклад: яскравість за командою <a class="anchor" id="example"></a>

**Завдання прикладу.** Додати до регулятора яскравості з роботи 2 керування з комп'ютера. Кнопка B1 працює, як і раніше, а прилад сам повідомляє про її натискання.

| Команда | Дія | Відповідь |
|---|---|---|
| `Set Level x` | яскравість $x$ = 0…100 % | `OK` |
| `Set Fade x` | тривалість зміни на 1 %, $x$ = 1…50 мс | `OK` |
| `Get all` | поточні налаштування | `Level = 40, Fade = 5` |

Програму поділено на дві частини. Функція `execute()` перетворює рядок команди на дію та відповідь і **нічого не знає про мікроконтролер**. Апаратна частина приймає байти, збирає рядок і надсилає відповідь. Зверніть увагу на чотири місця:

1. Обробник `USART2_IRQHandler` лише кладе байт у буфер. Команди виконує головний цикл.
2. `parse_uint()` відкидає все, крім цифр. Функція `atoi()` тут не підходить: для `40x` вона поверне 40, а для `abc` — 0.
3. Занадто довгий рядок дочитуємо до кінця й відповідаємо однією помилкою.
4. Перед `__WFI()` переривання заборонено. Інакше байт, що надійшов між перевіркою буфера й засинанням, чекав би наступного переривання.

Текст збігається з файлом `firmware/labs/lab3/main.c`.
''')
nb.c('example', SRC)
nb.code(r'''
mcu = Board(fw['example']); mcu.run(ms=50)
for c in ('Get all', 'Set Level 40', 'Set Fade 2', 'Get all', 'Set Level 101', 'Set Level 4O', 'Set Level', 'set level 5', 'X'*60, 'Get all'): ask(mcu, c)
n = len(mcu.uart_bytes()); mcu.uart_send('Set Level 80\rGet all\rSet Level 60\r'); mcu.run(ms=100); burst = lines_since(mcu, n)          # три команди без пауз
n = len(mcu.uart_bytes()); mcu.press(mcu.t + .01, .1, bounce=4); mcu.run(ms=250); event = lines_since(mcu, n)
for c, r in mcu.talk: print(f"  > {c if len(c) < 30 else c[:26] + '…':<30}{' | '.join(r)}")
print('Три команди підряд:', burst, '\nПісля натискання B1:', event, '\n')
D = duty_at(mcu, 'PA5', mcu.t - .03)
report([('кожна команда має рівно одну відповідь', all(len(r) == 1 for _, r in mcu.talk)), ('помилкові команди не змінили стану', mcu.talk[-1][1] == ['Level = 40, Fade = 2']),
        ('команди без пауз виконано всі', burst == ['OK', 'Level = 80, Fade = 2', 'OK']), (f'після кнопки яскравість 75 % (виміряно {D:.1%})', event == ['Level = 75'] and abs(D - .75) < .005)], mcu)
print(f'Завантаження ядра: {mcu.cpu_load():.2%}')
''', hidden=False)
nb.md(r'''
### 3. Перевірка розбору на комп'ютері <a class="anchor" id="host"></a>

Функція `execute()` не звертається до периферії, тому її можна зібрати звичайним компілятором і перевірити за частку секунди, без плати й емулятора. Замість таймерів підставляємо змінні. Додайте в таблицю два власні рядки, зокрема один з неочікуваним уведенням.
''')
nb.code(r'''
TEST = r"""
#define UNIT_TEST
#include "firmware.h"          /* текст прикладу з комірки вище, без апаратної частини */

static uint32_t level = 7, fade = 5;
void     dev_set_level(uint32_t p) { level = p; }
uint32_t dev_level(void)           { return level; }
void     dev_set_fade(uint32_t ms) { fade = ms; }
uint32_t dev_fade(void)            { return fade; }

int main(void)
{
    static const struct { const char *cmd, *want; uint32_t level; } t[] = {
        {"Get all",                 "Level = 7, Fade = 5",         7},
        {"Set Level 0",             "OK",                          0},
        {"Set Level 100",           "OK",                        100},
        {"  Set   Level  42 ",      "OK",                         42},    /* зайві пробіли */
        {"Set Level 101",           "ERROR level must be 0..100", 42},
        {"Set Level -1",            "ERROR level must be 0..100", 42},
        {"Set Level 40x",           "ERROR level must be 0..100", 42},
        {"Set Level 99999999999",   "ERROR level must be 0..100", 42},    /* не вміщується у 32 біти */
        {"Set Level 1 2",           "ERROR unknown command",      42},
        {"Set Fade 0",              "ERROR fade must be 1..50",   42},
        {"a b c d e f g h",         "ERROR unknown command",      42},
        {"   ",                     "ERROR unknown command",      42},
    };
    int bad = 0;
    for (unsigned i = 0; i < sizeof t / sizeof t[0]; i++) {
        char line[64], reply[64];
        strcpy(line, t[i].cmd);
        execute(line, reply, sizeof reply);
        int ok = !strcmp(reply, t[i].want) && level == t[i].level;
        bad += !ok;
        printf("%-4s %-26s -> %s\n", ok ? "ok" : "BAD", t[i].cmd, reply);
    }
    printf("помилок: %d\n", bad);
    return bad;
}
"""
print(host_test({'test.c': TEST, 'firmware.h': src['example']}))
''', hidden=False)
nb.md('''
### 4. 🔬 Термінал <a class="anchor" id="terminal"></a>

Введіть команду або кілька команд через крапку з комою і натисніть Enter. Спробуйте зламати прилад: зайві пробіли, літери замість цифр, дуже довгий рядок.
''')
nb.code(r'''
def terminal(commands='Set Fade 1; Set Level 30; Get all'):
    m = Board(fw['example']); m.run(ms=10)
    for c in commands.split(';'): print(f"> {c.strip()}\n{chr(10).join(ask(m, c.strip(), 150))}")
    print(f"\nЯскравість LD2 через {m.t:.2f} с: {duty_at(m, 'PA5', m.t - .03):.0%}")

interact(terminal, commands=widgets.Text(value='Set Fade 1; Set Level 30; Get all', description='Команди:', continuous_update=False, layout=widgets.Layout(width='620px')));
''')
nb.md('''
### 5. Осцилограма обміну <a class="anchor" id="line"></a>

Виміряйте тривалість біта, тривалість відповіді за формулою (1) і час реакції приладу.
''')
nb.code(r'''
mcu = Board(fw['example']); mcu.run(ms=5); cmd = 'Get all\r'; t0 = mcu.t; mcu.uart_send(cmd); mcu.run(ms=5)
t_end = t0 + 10*len(cmd)/115200; falls = [t for t in mcu.edges('PA2', rising=False) if t > t0]; reply = mcu.uart_text().replace('\n', '\r\n')
bits = [b for ch in cmd.encode() for b in [0, *[ch >> i & 1 for i in range(8)], 1]]; ms = lambda t: (t - t0)*1e3           # емулятор не записує форму сигналу RX: будуємо її за надісланими байтами
fig, ax = plt.subplots(figsize=(11, 3)); ax.step([-.1, *[ms(t0 + i/115200) for i in range(len(bits))], 3.2], np.array([1, *bits, 1])*.8 + 1.2, where='post', color='#ea580c')
tr = [(t, v) for t, v in mcu.trace('PA2') if t > t0]; ax.step([-.1, *[ms(t) for t, _ in tr], 3.2], np.array([1, *[v for _, v in tr], 1])*.8, where='post', color='#2563eb')
ax.set_yticks([.4, 1.6], ['PA2 (TX), виміряно', 'PA3 (RX), розрахунок']); ax.set_xlim(-.1, 3.2); ax.set_xlabel('Час, мс'); ax.set_title('Команда «Get all» і відповідь'); plt.tight_layout(); plt.show()
last = mcu.uart_tx['USART2'][-1][0] + 10/115200               # журнал зберігає початок кадру
gaps = np.diff(falls); bit = min(g for g in gaps if g > 1e-6)/2
for name, f, x in (('тривалість біта, мкс', 1e6/115200, bit*1e6), (f'відповідь, {len(reply)} {noun(len(reply), "байт")}, мс', 10*len(reply)/115200*1e3, (last - falls[0])*1e3)):
    print(f'{name:<34}розрахунок {f:7.3f}   виміряно {x:7.3f}   відхилення {(x/f - 1)*100:+.2f} %')
print(f'від кінця команди до початку відповіді: {(falls[0] - t_end)*1e6:.0f} мкс')
''', hidden=False)
nb.md(r'''
### 6. Запуск на платі <a class="anchor" id="board"></a>

```bash
cd firmware
./run_app.sh labs/lab3 flash
picocom -b 115200 --omap crlf /dev/ttyACM0      # вихід: Ctrl+A, Ctrl+X
```

У Windows відкрийте порт «STMicroelectronics STLink Virtual COM Port» у PuTTY або Tera Term. Термінал зазвичай не показує того, що ви набираєте, бо прилад не надсилає символи назад. Увімкніть локальне відлуння (у picocom — параметр `--echo`).

Те саме з програми на Python (бібліотека pyserial), яку зручно використати для автоматичних вимірювань:

```python
import serial

with serial.Serial('/dev/ttyACM0', 115200, timeout=0.5) as port:
    def ask(cmd):
        port.write((cmd + '\r').encode())
        return port.readline().decode().strip()

    print(ask('Get all'))
    for level in range(0, 101, 10):
        assert ask(f'Set Level {level}') == 'OK'
```

---
## Індивідуальні завдання <a class="anchor" id="variants"></a>

Варіант розширює **ваш прилад з роботи 2 з тим самим номером**: виводи ті самі, кнопки й індикація працюють далі. Дотримуйтеся правил протоколу з теоретичних відомостей. Швидкість — 115200 бод, 8N1. Приймання — у перериванні або через DMA.

| Варіант | Команди |
|:---:|---|
| 1 | **Два сервоприводи.** `Set n x` — повернути сервопривід $n$ (1 або 2) на кут $x$ = 0…180°. `Set all x` — обидва на кут $x$. `Get all` — поточні кути, наприклад `1 = 45, 2 = 120`. Кути правильні й після руху від кнопки B1. |
| 2 | **Колір RGB.** `Set R G B` — яскравість трьох кольорів, кожна 0…255 (G — PA7), наприклад `Set 15 150 89`; ефект перетікання при цьому зупиняється. `Get LED` — поточний колір, наприклад `R = 15, G = 150, B = 89`, також під час ефекту. Натискання B1 знову запускає ефект, G під час нього погашений. |
| 3 | **Генератор.** `Freq List` — усі доступні частоти в герцах через кому з пробілом. `Set Freq x` — установити частоту зі списку (іншої — помилка). `Set PW x` — коефіцієнт заповнення $x$ = 1…99 %. Кнопки перемикають значення, як у роботі 2. |
| 4 | **Частотомір.** `Get Freq x` — надсилати виміряну частоту кожні $x$ = 1…10 с; `Get Freq 0` — один раз. Формат: `Freq = 1000` (герци; без сигналу або після його зникнення — 0). `Stop` — припинити (відповідь `OK`). Перше значення надсилається одразу, воно і є відповіддю на команду. |
| 5 | **Сервоприводи із синхронізацією.** `Set n x` — кут $x$ = 0…180° для сервоприводу $n$. `Sync 12` — повернути другий привід на кут першого; `Sync 21` — перший на кут другого. `Get n` — поточний кут, наприклад `Angle = 45`. Після команд кнопка B1 рухає приводи від поточних кутів. |
| 6 | **Колір і блимання.** `Set R G B` — яскравість, кожна 0…255. `Set Blink x` — блимати з частотою $x$ = 1…5 Гц (половину періоду світить), 0 — світити постійно. Команди незалежні: `Set R G B` під час блимання змінює лише колір, `Set Blink` кольору не змінює. Кнопки змінюють яскравість на 10 % від заданого значення; після `Set 0 0 0` натискання її збільшує. |
| 7 | **Вимірювач відстані.** `Get Dist x` — надсилати відстань кожні $x$ = 1…5 с; `Get Dist 0` — кожні 0,5 с. Формат: `Dist = 45` (сантиметри). Якщо датчик не відповідає, замість цього надсилати `ERROR no echo`. `Stop` — припинити (відповідь `OK`). Перше значення надсилається одразу, воно і є відповіддю на команду. |

**Підказки.** У командах `Set R G B` і `Set n x` друге слово — число: спершу перевірте кількість слів. Періодичні повідомлення готує не обробник таймера, а головний цикл: обробник лише встановлює прапорець. Для яскравості 0…255 зручно взяти `ARR` = 254: тоді `CCR` дорівнює заданому числу, а 255 означає 100 %.

---
## Ваша програма та автоматична перевірка <a class="anchor" id="my"></a>

Установіть номер варіанта, вставте свою програму замість заготовки й виконайте обидві комірки. Якщо працюєте з HAL, замініть заголовок комірки на `%%stm32 my hal` і під'єднайте `course.h`. Перевірка надсилає правильні й помилкові команди та вимірює сигнали на виводах. Залиште в головному циклі сон `__WFI()`, як у прикладі: без нього емулятор виконує кожен такт порожнього циклу, і перевірка триває кілька хвилин замість кількох десятків секунд.
''')
nb.code('VARIANT = 1        # <-- номер вашого варіанта (1..7)', hidden=False)
nb.c('my', r'''
#include "stm32g4xx.h"

int main(void)
{
    /* 1. Перенесіть сюди ініціалізацію і обробники зі своєї програми роботи 2.
     * 2. Налаштуйте послідовний порт: виводи PA2, PA3, 115200 бод, переривання приймача.
     * 3. Додайте кільцевий буфер, збирання рядка та функцію виконання команд. */

    while (1)
        __WFI();
}
''')
CHECK = r'''
L4 = ['PB0', 'PB1', 'PB2', 'PB10']; RGB = ('PA6', 'PA7', 'PB0')
nums = lambda r: [int(x) for x in re.findall(r'-?\d+', ' '.join(r))]
fine = lambda r: len(r) == 1 and not r[0].startswith('ERROR')
fail = lambda r: len(r) == 1 and r[0].startswith('ERROR')
near = lambda a, b, tol: len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))
leds = lambda m: [m.level(p) for p in L4]

def rgb(m):
    """Яскравості 0…255 за цілим числом періодів ШІМ протягом останніх 30 мс."""
    out = []
    for p in RGB:
        e = m.edges(p, t0=m.t - .03); out.append(255*(duty_at(m, p, e[0], e[-1] - e[0]) if len(e) > 1 else level_at(m, p, m.t)))
    return out

def angle(m, pin):
    """Кут за останнім імпульсом: 0,5 мс — 0°, 2,5 мс — 180°."""
    p = pulses(m, pin, m.t - .06); return (p[-1][1]*1e3 - .5)*90 if p else -999
def angles(m): m.run(ms=60); return [angle(m, 'PA6'), angle(m, 'PA7')]
def servo_ok(m):
    P = [pulses(m, p, .03, m.t) for p in ('PA6', 'PA7')]
    return all(len(x) > 10 and np.allclose(np.diff([s for s, _ in x]), .02, atol=2.1e-3) and all(.48e-3 < w < 2.52e-3 for _, w in x) for x in P)

def start(new):
    m = new()
    for p in ('PB4', 'PB5'): m.drive(p, 1)                    # додаткові кнопки не натиснуто
    m.run(ms=100); return m

def protocol(new, good, bad):
    """Правила протоколу, спільні для всіх варіантів."""
    m = start(new); r = ask(m, good); items = [(f'на «{good}» є рівно один рядок відповіді, не ERROR' + ('' if fine(r) else f' (отримано {r})'), fine(r))]
    miss = [f'«{c}» → {x}' for c in bad + ['Hello', 'Set', 'Get'] for x in [ask(m, c)] if not fail(x)]
    items.append(('на помилкові команди прилад відповідає одним рядком ERROR' + ('' if not miss else ': ' + '; '.join(miss[:4])), not miss))
    n = len(m.uart_bytes()); m.uart_send('\r\n\n'); m.run(ms=30); e = lines_since(m, n); a, b = ask(m, good, end='\n'), ask(m, good, end='\r\n')
    items.append(('кінець рядка \\r, \\n або \\r\\n; порожній рядок без відповіді', not e and fine(a) and fine(b)))
    n = len(m.uart_bytes()); m.uart_send('A'*2000 + '\r'); m.run(ms=220); e = lines_since(m, n); r = ask(m, good); items.append((f'рядок із 2000 символів: одна відповідь ERROR (отримано {len(e)}), далі прилад працює', fail(e) and fine(r)))
    ram = max((len(x) for x in re.findall(b'A+', bytes(m.uc.mem_read(0x20000000, 32*1024)))), default=0); big = max((x[1] for k, x in m.fw.symbols.items() if m.fw.kind[k] == 'OBJECT' and x[0] >= 0x20000000), default=0)
    items.append(('довгий рядок не вийшов за межі буфера' + (f': у пам\'яті {ram} {noun(ram, "символ")} підряд, а найбільший масив має {big} {noun(big, "байт")}' if ram > big + 4 else ''), ram <= big + 4))
    n = len(m.uart_bytes()); m.uart_send((good + '\r')*4); m.run(ms=120); r = lines_since(m, n)
    items.append((f'чотири команди без пауз: відповідей {len(r)}', len(r) == 4 and all(fine([x]) for x in r)))
    return m, items

def check_1(new):
    p, items = protocol(new, 'Get all', ['Set 3 10', 'Set 0 10', 'Set 1 181', 'Set 1 -5', 'Set 1 4x', 'Set 1', 'Set all', 'Set all 200', 'Set 1 10 20'])
    m = start(new); s = angles(m); r0 = nums(ask(m, 'Get all')); a1 = ask(m, 'Set 1 45'); p1 = angles(m); a2 = ask(m, 'Set 2 100'); p2 = angles(m); a3 = ask(m, 'Set all 130'); p3 = angles(m); r3 = nums(ask(m, 'Get all'))
    ask(m, 'Set 1 181'); ask(m, 'Set all 1x'); p4 = angles(m); ask(m, 'Set all 90'); m.press(m.t + .01, .8, bounce=3); m.run(s=1); p5 = angles(m); r5 = nums(ask(m, 'Get all')); near_ = lambda r, p: len(r) == 4 and [r[0], r[2]] == [1, 2] and near([r[1], r[3]], p, 2)
    return m, ['PA6', 'PA7'], items + [('після ввімкнення 0° і 180°, як у роботі 2; Get all їх повідомляє', near(s, [0, 180], 2) and near_(r0, s)), (f'Set 1 45, потім Set 2 100: кути {p1[0]:.0f}° і {p2[1]:.0f}°, інший привід не рухається', fine(a1) and fine(a2) and near(p1, [45, 180], 1.5) and near(p2, [45, 100], 1.5)),
        (f'Set all 130: кути {p3[0]:.0f}° і {p3[1]:.0f}°, Get all → {r3}', fine(a3) and near(p3, [130, 130], 1.5) and near_(r3, [130, 130])), ('помилкова команда не змінює кутів', near(p4, p3, 1)),
        (f'кнопка B1 рухає приводи далі, Get all → {r5}', abs(p5[0] - 90) > 10 and abs(p5[1] - 90) > 10 and near_(r5, p5)), ('імпульси 50 Гц тривалістю 0,5…2,5 мс', servo_ok(m))]

def check_2(new):
    p, items = protocol(new, 'Get LED', ['Set 1 2', 'Set 1 2 3 4', 'Set 256 0 0', 'Set 0 0 -1', 'Set 1 2 x', 'Get', 'Get led'])
    m = start(new); m.run(s=2); e0 = nums(ask(m, 'Get LED')); d0 = rgb(m); a = ask(m, 'Set 15 150 89'); d1 = rgb(m); r1 = nums(ask(m, 'Get LED')); m.run(s=1); d2 = rgb(m); ask(m, 'Set 300 0 0'); d3 = rgb(m); ask(m, 'Set 255 255 255'); d4 = rgb(m); ask(m, 'Set 0 0 0'); d5 = rgb(m)
    m.press(m.t + .01, .1, bounce=3); m.run(s=.6); d6 = rgb(m); m.run(s=2); d7 = rgb(m); r7 = nums(ask(m, 'Get LED'))
    return m, list(RGB), items + [(f'Get LED під час ефекту → {e0}, на виводах {[round(x) for x in d0]}', near(e0, d0, 6) and d0[0] > 100), (f'Set 15 150 89: на виводах {[round(x) for x in d1]}, Get LED → {r1}', fine(a) and near(d1, [15, 150, 89], 1.5) and r1 == [15, 150, 89]), ('після Set колір не змінюється', near(d2, d1, 1)),
        ('помилкова команда не змінює кольору', near(d3, d1, 1)), ('Set 255 255 255 — повна яскравість, Set 0 0 0 — погашений', near(d4, [255]*3, .5) and near(d5, [0]*3, .5)), ('B1 знову запускає ефект, Get LED повідомляє поточний колір', max(abs(d7[0] - d6[0]), abs(d7[2] - d6[2])) > 15 and d7[1] < 2 and near(r7, d7, 6))]

def check_3(new):
    p, items = protocol(new, 'Freq List', ['Set Freq 101', 'Set Freq', 'Set Freq abc', 'Set PW 0', 'Set PW 100', 'Set PW 5.5', 'Set PW', 'Freq', 'Freq List 1'])
    m = start(new); r = ask(m, 'Freq List', 80); F = nums(r); u = sorted(F); even = len(u) >= 20 and abs(u[0] - 100) <= 2 and abs(u[-1] - 10000) <= 50 and np.ptp(np.diff(u)) < .25*np.mean(np.diff(u)) + 2; items.append((f'Freq List: {len(F)} частот від {min(F, default=0)} до {max(F, default=0)} Гц, рівномірно, через «, »', even and len(set(F)) == len(F) and r[0].count(', ') == len(F) - 1))
    fr = lambda: m.freq('PA6', m.t - .035) if len(m.edges('PA6', t0=m.t - .035)) > 2 else 0; du = lambda p='PA6': duty_at(m, p, m.t - 2/max(fr(), 100) - 1e-4, 2/max(fr(), 100)); res = []
    for f in ([u[0], u[1], u[len(u)//2], u[-1]] if u else []): a = ask(m, f'Set Freq {f}', 60); res.append((f, fr(), fine(a)))
    items.append(('Set Freq: ' + ', '.join(f'{f} → {x:.0f} Гц' for f, x, _ in res), bool(res) and all(ok and abs(x/f - 1) < .01 for f, x, ok in res)))
    ask(m, f'Set Freq {u[2] if u else 1000}', 60); f0 = fr(); res = []
    for w in (1, 37, 99): a = ask(m, f'Set PW {w}', 60); res.append((w, du()*100, du('PA7')*100, fine(a), fr()))
    items.append(('Set PW: ' + ', '.join(f'{w} → {x:.1f} %' for w, x, *_ in res) + '; частота не змінюється, PA7 інверсний', all(ok and abs(x - w) < .5 and abs(x + y - 100) < .5 and abs(f - f0) < .005*f0 for w, x, y, ok, f in res)))
    ask(m, 'Set PW 100', 60); ask(m, f'Set Freq {u[0] + 1 if u else 1}', 60); items.append(('помилкова команда не змінює сигналу', abs(du() - .99) < .006 and abs(fr() - f0) < .005*f0))
    ask(m, 'Set PW 50', 60); m.press(m.t + .005, .08, bounce=3); m.run(ms=250); f1 = fr(); d1 = du(); m.press(m.t + .005, .08, pin='PB4', active=0, bounce=3); m.run(ms=250)
    items.append((f'кнопки працюють: B1 — {f0:.0f} → {f1:.0f} Гц, PB4 — {d1:.0%} → {du():.0%}', bool(F) and abs(f1 - f0) > 5 and min(abs(f1/x - 1) for x in F) < .01 and abs(du() - d1) > .01 and abs(fr() - f1) < .01*f1)); return m, ['PA6', 'PA7'], items

def stream(m, s):
    """Рядки, що надійшли протягом s секунд: [(час, текст), …]."""
    n = len(m.uart_bytes()); m.run(s=s); q, out, buf = m.uart_tx.get('USART2', [])[n:], [], b''
    for t, b, *_ in q:
        if b in (10, 13):
            if buf: out.append((t, buf.decode('utf-8', 'replace')))
            buf = b''
        else: buf += bytes([b])
    return out

def periodic(q, T): return len(q) >= 2 and np.allclose(np.diff([t for t, _ in q]), T, atol=.05*T + .02)

def check_4(new):
    sig = lambda f: (lambda: (lambda m: (m.square('PA0', f), m)[1])(new()))
    p, items = protocol(sig(1200), 'Get Freq 0', ['Get Freq 11', 'Get Freq', 'Get Freq 1.5', 'Get Freq -1', 'Get Freq x', 'Get Freq 1 1', 'Stop 1'])
    m = new(); m.drive('PA0', 0); m.run(ms=300); z = ask(m, 'Get Freq 0'); quiet = stream(m, 1.2); items.append((f'без сигналу: {z}, повідомлення одне', fine(z) and nums(z) == [0] and not quiet)); res = []
    for f, k in ((110, 1), (1200, 2), (5000, 3), (9900, 4)): m = new(); m.square('PA0', f, .3); m.run(ms=300); r = ask(m, 'Get Freq 0'); res.append((f, r, k, sum(leds(m))))
    items.append(('Get Freq 0: ' + ', '.join(f'{f} Гц → {" ".join(r)}' for f, r, *_ in res), all(fine(r) and len(nums(r)) == 1 and abs(nums(r)[0]/f - 1) < .01 for f, r, *_ in res))); items.append(('світлодіоди показують діапазон, як у роботі 2', all(a == b for *_, a, b in res)))
    m = new(); m.square('PA0', 2000, .5, t_end=2.4); m.square('PA0', 4000, .5, t=2.4, t_end=5); m.run(ms=300); a = ask(m, 'Get Freq 1'); q = stream(m, 3.3); v = [nums([s]) for _, s in q]; w = ask(m, 'Get Freq 11'); items.append((f'Get Freq 1: перше значення одразу, далі щосекунди ({len(q)} за 3,3 с)', fine(a) and near(nums(a), [2000], 20) and len(q) == 3 and periodic(q, 1)))
    items.append((f'передаються свіжі значення ({", ".join(s for _, s in q)})', len(v) == 3 and near(v[0], [2000], 20) and near(v[-1], [4000], 40))); s = ask(m, 'Stop'); q = stream(m, 2.5); items.append((f'Stop припиняє передавання (потім ще {len(q)} {noun(len(q), "рядок")})', bool(s) and 'OK' in s and not q)); z = ask(m, 'Get Freq 0'); items.append((f'сигнал зник: {z}, а не останнє виміряне значення', fine(z) and nums(z) == [0])); return m, ['PA0'] + L4, items

def check_5(new):
    p, items = protocol(new, 'Get 1', ['Set 3 10', 'Set 1 181', 'Set 1 -5', 'Set 1 4x', 'Set 1', 'Sync 11', 'Sync 13', 'Sync', 'Sync 12 1', 'Get 3', 'Get 1 2'])
    m = start(new); s = angles(m); r0 = nums(ask(m, 'Get 1')) + nums(ask(m, 'Get 2')); a1 = ask(m, 'Set 1 30'); p1 = angles(m); a2 = ask(m, 'Sync 12'); p2 = angles(m); ask(m, 'Set 2 150'); p3 = angles(m); a3 = ask(m, 'Sync 21'); p4 = angles(m); r4 = nums(ask(m, 'Get 1')) + nums(ask(m, 'Get 2')); ask(m, 'Set 1 181'); ask(m, 'Sync 22'); p5 = angles(m)
    ask(m, 'Set 1 60'); ask(m, 'Set 2 120'); m.press(m.t + .01, .7, bounce=3); m.run(s=.9); p6 = angles(m); r6 = nums(ask(m, 'Get 1')) + nums(ask(m, 'Get 2'))
    return m, ['PA6', 'PA7'], items + [('після ввімкнення обидва кути 90°, як у роботі 2', near(s, [90, 90], 2) and near(r0, [90, 90], 1)), (f'Set 1 30: кути {p1[0]:.0f}° і {p1[1]:.0f}°', fine(a1) and near(p1, [30, 90], 1.5)), (f'Sync 12: кути {p2[0]:.0f}° і {p2[1]:.0f}° (другий стає як перший)', fine(a2) and near(p2, [30, 30], 1.5)),
        (f'Set 2 150, Sync 21: кути {p4[0]:.0f}° і {p4[1]:.0f}° (перший стає як другий), Get → {r4}', fine(a3) and near(p3, [30, 150], 1.5) and near(p4, [150, 150], 1.5) and near(r4, [150, 150], 1)), ('помилкова команда не змінює кутів', near(p5, p4, 1)),
        (f'B1 рухає приводи від заданих кутів 60° і 120°: стало {p6[0]:.0f}° і {p6[1]:.0f}°, Get → {r6}', 65 < p6[0] < 140 and 40 < p6[1] < 115 and near([p6[0] - 60], [120 - p6[1]], 4) and near(r6, p6, 2)), ('імпульси 50 Гц тривалістю 0,5…2,5 мс', servo_ok(m))]

def check_6(new):
    p, items = protocol(new, 'Set 10 20 30', ['Set 1 2', 'Set 1 2 3 4', 'Set 256 0 0', 'Set 0 0 -1', 'Set 1 2 x', 'Set Blink 6', 'Set Blink', 'Set Blink 1.5', 'Set Blink x'])
    m = start(new); d0 = rgb(m); a = ask(m, 'Set 200 100 50'); d1 = rgb(m); m.run(s=.6); d2 = rgb(m)
    def blink(cmd):
        a = ask(m, cmd); t = m.t + .05; m.run(s=2.1); y = np.array([[duty_at(m, p, t + .01*i, .01) for i in range(200)] for p in RGB]); on = y[0] > .02; edges = int(np.sum(np.diff(on.astype(int)) == 1)); full = [float(np.median(v[on]))*255 if on.any() else 0 for v in y]
        return fine(a), edges, float(on.mean()), full
    b2, b5 = blink('Set Blink 2'), blink('Set Blink 5'); ask(m, 'Set Blink 6'); bs = blink('Set 50 100 200'); b0 = blink('Set Blink 0'); a3 = ask(m, 'Set 0 0 0'); d3 = rgb(m); m.press(m.t + .01, .08, bounce=3); m.run(ms=250); d4 = rgb(m); m.press(m.t + .01, .08, pin='PB5', active=0, bounce=3); m.run(ms=250); d5 = rgb(m)
    return m, list(RGB), items + [('після ввімкнення світлодіод погашений', near(d0, [0]*3, .5)), (f'Set 200 100 50: на виводах {[round(x) for x in d1]}', fine(a) and near(d1, [200, 100, 50], 1.5) and near(d2, d1, 1)), (f'Set Blink 2: спалахів за 2 с — {b2[1]}, світить {b2[2]:.0%} часу', b2[0] and abs(b2[1] - 4) <= 1 and abs(b2[2] - .5) < .06),
        (f'Set Blink 5: спалахів за 2 с — {b5[1]}; колір під час спалаху {[round(x) for x in b5[3]]}', b5[0] and abs(b5[1] - 10) <= 1 and near(b5[3], [200, 100, 50], 8)), (f'Set 50 100 200 під час блимання змінює лише колір: {[round(x) for x in bs[3]]}, спалахів — {bs[1]}', bs[0] and abs(bs[1] - 10) <= 1 and near(bs[3], [50, 100, 200], 8)), ('Set Blink 0: світить постійно, колір збережено', b0[0] and b0[2] == 1 and near(b0[3], [50, 100, 200], 8)),
        ('кнопки B1 і PB5 після Set 0 0 0 додають по 10 % своєму кольору', fine(a3) and near(d3, [0]*3, .5) and near(d4, [25.5, 0, 0], 2) and near(d5, [25.5, 0, 25.5], 2))]

def sonar(m, dist):
    """Модель HC-SR04: луна через 0,45 мс після імпульсу TRIG; dist(t) — сантиметри або None (датчик не відповідає)."""
    m.drive('PA0', 0); orig = m.pin_update; st = {'t': None, 'bad': 0}
    def upd(pin):
        v0 = m.traces['PB5'][-1][1] if m.traces.get('PB5') else 0; orig(pin)
        if pin == 'PB5' and m.traces['PB5'][-1][1] != v0:
            if not v0: st['t'] = m.t
            elif st['t'] is not None:
                st['bad'] += m.t - st['t'] < 9.9e-6; x = dist(m.t)
                if x is not None: m.drive('PA0', 1, m.t + .45e-3); m.drive('PA0', 0, m.t + .45e-3 + 58e-6*x)
    m.pin_update = upd; return st

def check_7(new):
    def board(dist): m = new(); m.st = sonar(m, dist); return m
    p, items = protocol(lambda: board(lambda t: 60), 'Stop', ['Get Dist 6', 'Get Dist', 'Get Dist 1.5', 'Get Dist -1', 'Get Dist x', 'Get Dist 1 1', 'Stop 1'])
    res = []
    for d, k in ((8, 4), (45, 3), (90, 1), (180, 0)): m = board(lambda t: d); m.run(ms=600); r = ask(m, 'Get Dist 5'); res.append((d, r, k, sum(leds(m))))
    items.append(('Get Dist: ' + ', '.join(f'{d} см → {" ".join(r)}' for d, r, *_ in res), all(fine(r) and near(nums(r), [d], 1) for d, r, *_ in res))); items.append(('світлодіоди показують відстань, як у роботі 2', all(a == b for *_, a, b in res)))
    m = board(lambda t: 40 if t < 2.2 else 70); m.run(ms=600); a = ask(m, 'Get Dist 0'); q = stream(m, 1.7); items.append((f'Get Dist 0: перше значення одразу, далі кожні 0,5 с ({len(q)} за 1,7 с)', fine(a) and len(q) == 3 and periodic(q, .5)))
    a = ask(m, 'Get Dist 1'); q = stream(m, 3.3); ask(m, 'Get Dist 6'); items.append((f'Get Dist 1: щосекунди, свіжі значення ({", ".join(s for _, s in q)})', len(q) == 3 and periodic(q, 1) and near(nums([q[-1][1]]), [70], 1)))
    s = ask(m, 'Stop'); q = stream(m, 1.8); items.append((f'Stop припиняє передавання (потім ще {len(q)} {noun(len(q), "рядок")})', 'OK' in s and not q)); bad = m.st['bad']
    m2 = board(lambda t: None); m2.run(ms=600); r = ask(m2, 'Get Dist 5', 150); items.append((f'датчик не відповідає: {r}', fail(r))); items.append(('імпульс TRIG не коротший за 10 мкс', bad == 0)); return m, ['PB5', 'PA0'] + L4, items

def check(variant=None, name='my'):
    if name == 'my' and not re.search('USART|HAL_UART|console_init', src['my']):
        print('⏳ Програму ще не виконано: у комірці %%stm32 my лише заготовка.'); return
    v = variant or VARIANT; m, pins, items = globals()[f'check_{v}'](lambda: Board(fw[name]))
    print(f'Варіант {v}. Фрагмент діалогу:'); [print(f"  > {c:<18}{' | '.join(r)[:90]}") for c, r in getattr(m, 'talk', [])[:10]]
    t1 = max((t for p in pins for t, _ in m.trace(p)), default=m.t); scope(m, pins, t0=max(t1 - {1: .07, 5: .07, 3: .003, 4: .002, 7: .15}.get(v, .005), 0), t1=t1 + 1e-4, title=f'Варіант {v}: останні зміни сигналів під час перевірки'); plt.show()
    used = {e[2] for e in m.exceptions} - {'SysTick', 'Reset'}; dma = any(x.startswith('DMA') for x in used)
    items.append(('приймання працює через переривання або DMA: ' + (', '.join(sorted(used)) or 'переривань не виявлено'), 'USART2' in used or dma))
    return report(items, m)
'''
nb.code(CHECK.strip('\n') + "\n\nresult = check()")
nb.md('''
---
## Зміст звіту <a class="anchor" id="report"></a>

1. Тема, мета, завдання варіанта.
2. Схема під'єднання.
3. Розрахунок `BRR`, фактичної швидкості та похибки за формулою (2); тривалість найдовшої відповіді за формулою (1).
4. Таблиця команд: формат, межі параметрів, відповідь, можливі помилки.
5. Структурна схема програми: що виконують обробники, а що — головний цикл.
6. Текст програми з коментарями; таблиця тестів розбору команд і їхній результат.
7. Діалог з емулятора, результат автоматичної перевірки, знімок вікна термінала під час роботи з платою.
8. Висновки. Якщо ви користувалися засобами штучного інтелекту, зазначте, для чого саме і як перевірили результат.
''')
nb.md(nb.section('Контрольні питання', 'control') + '''

1. Скільки часу передається рядок із 40 символів на швидкості 9600 бод, формат 8N1?
2. Обчисліть `BRR` і похибку для 921600 бод, якщо $f_{CK} = 16$ МГц. Чи можна користуватися такою швидкістю?
3. Що станеться, якщо програма не прочитає `RDR` до надходження наступного байта? Який байт буде втрачено?
4. Чому обробник переривання не повинен сам виконувати команду й надсилати відповідь?
5. Чому місткість кільцевого буфера зручно робити степенем двійки? Навіщо `volatile` біля `rx_head` і `rx_tail`?
6. Чим `parse_uint()` краща за `atoi()` для розбору команд?
7. Що зробить програма прикладу, якщо надіслати рядок із 300 символів? А якби довжину не перевіряли?
8. Навіщо забороняти переривання перед `__WFI()` і чому МК усе одно прокинеться?
9. Чому прилад має відповідати навіть на помилкову команду?
10. Яку перевагу дає поділ програми на `execute()` та апаратну частину?
''')
nb.conclusions()
nb.footer()
if __name__ == '__main__': print(nb.save())

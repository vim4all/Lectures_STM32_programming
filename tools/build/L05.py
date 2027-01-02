from nbgen import *

n = NB('05')
n.header(['Символи й переміщення: як компонувальник з\'єднує об\'єктні файли та бібліотеки',
          'Секції, скрипт компонувальника, адреси зберігання та виконання (LMA і VMA)',
          'Карта пам\'яті, файл <code>.map</code>, вилучення невикористаного коду',
          'Таблиця векторів і <code>Reset_Handler</code>: що відбувається до <code>main()</code>',
          'Стек і купа: як оцінити запас і чим загрожує переповнення',
          'Формати ELF, BIN, Intel HEX та способи запису прошивки у Flash'])
n.toc([(0, 'Компонувальник: символи та переміщення', 'linker'),
       (1, 'Дві помилки компонування', 'link-errors'),
       (1, 'Статичні бібліотеки та newlib-nano', 'libs'),
       (0, 'Секції та скрипт компонувальника', 'ld'),
       (1, '⚙️ Де опинилася кожна змінна', 'demo-place'),
       (1, 'Скрипт компонувальника по частинах', 'script'),
       (1, 'Карта пам\'яті та файл .map', 'map'),
       (1, '🔬 Одне слово const', 'demo-const'),
       (0, 'Запуск: від скидання до main()', 'startup'),
       (1, 'Таблиця векторів', 'vectors'),
       (1, '🔬 Reset_Handler крок за кроком', 'demo-reset'),
       (1, '⚙️ Що буде без коду запуску', 'demo-noinit'),
       (0, 'Стек і купа', 'stack'),
       (1, '⚙️ Вимірювання глибини стека', 'demo-paint'),
       (1, '⚙️ Переповнення стека', 'demo-overflow'),
       (0, 'Файли прошивки та запис у Flash', 'files'),
       (1, '🔬 Рядок Intel HEX', 'demo-hex'),
       (1, 'Способи запису та режими запуску', 'flash'),
       (1, '⚙️ Власна секція: блок налаштувань за сталою адресою', 'demo-config'),
       (0, '📌 Підсумок лекції', 'summary'),
       (0, '📚 Рекомендована література', 'references')])
n.setup(r'''
# ---------- допоміжні функції цієї лекції ----------
import tempfile, re
from stm32.build import CPU, INC, DEF
from stm32.sim import exc_name, A
from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_CODE
BLUE, RED, GREEN, ORANGE, VIOLET, GRAY = '#4f46e5', '#dc2626', '#0d9488', '#ea580c', '#7c3aed', '#64748b'
LD = open(f'{FW}/STM32G431XX_FLASH.ld', encoding='utf-8').read()          # скрипт компонувальника проєкту

def clean(text):
    """Прибрати з повідомлень довгі шляхи до тимчасових тек і до самого компонувальника."""
    return re.sub(r'/usr/\S*/(ld|bin/ld):', 'ld:', re.sub(r'/tmp/([^\s/]*/)?(?=[\w.]+)', '', text)).strip()

def try_build(files, **kw):
    """Зібрати й надрукувати повідомлення, якщо збирання не вдалося."""
    try: f = build(files, **kw); print('зібрано без помилок'); return f
    except BuildError as e: print(clean(str(e)))

def ld_part(start, stop):
    """Фрагмент справжнього скрипту від рядка start до рядка stop, без порожніх рядків."""
    i = LD.index(start); t = LD[i:LD.index(stop, i) + len(stop)]; print('\n'.join(l for l in t.splitlines() if l.strip()))

def block(ax, x, y, w, h, text, color=BLUE, fs=10, fill=.13, **kw):
    ax.add_patch(patches.Rectangle((x, y), w, h, fc=color, ec='none', alpha=fill)); ax.add_patch(patches.Rectangle((x, y), w, h, fc='none', ec=color, lw=1.4))
    ax.text(x + w/2, y + h/2, text, ha='center', va='center', fontsize=fs, **kw)

def arrow(ax, p, q, color='#334155', text='', dy=.12, fs=9, style='-|>', **kw):
    ax.annotate('', q, p, arrowprops=dict(arrowstyle=style, color=color, lw=1.6, **kw))
    if text: ax.text((p[0] + q[0])/2, (p[1] + q[1])/2 + dy, text, ha='center', va='bottom', fontsize=fs, color=color)

def canvas(w, h, figsize):
    fig, ax = plt.subplots(figsize=figsize); ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis('off'); ax.grid(False); return ax
''')

# ================================================================= 1
n.md(r'''
---

# Компонувальник: символи та переміщення <a class="anchor" id="linker"></a>

''' + n.goals(['Пояснювати, що таке символ і переміщення та що саме робить компонувальник',
               'Виправляти помилки <code>undefined reference</code> і <code>multiple definition</code>',
               'Створювати й під\'єднувати статичну бібліотеку, пояснювати різницю між newlib і newlib-nano']) + n.concepts([
    ('Компонувальник (linker)', 'Програма <code>ld</code>, яка об\'єднує об\'єктні файли, призначає адреси та записує їх у код'),
    ('Символ (symbol)', 'Ім\'я функції або змінної разом з її адресою; у файлі <code>.o</code> символ або визначено, або він «потрібен»'),
    ('Переміщення (relocation)', 'Вказівка «в це місце коду підставити адресу такого-то символу»'),
    ('Слабкий символ (weak)', 'Визначення за замовчуванням, яке поступається звичайному з тим самим ім\'ям'),
    ('Статична бібліотека (.a)', 'Архів об\'єктних файлів; компонувальник бере з нього лише потрібні'),
    ('newlib-nano', 'Зменшена стандартна бібліотека C для мікроконтролерів')]))
n.md(r'''
У Лекції 4 ми зупинилися на об'єктних файлах. У кожному є справжній машинний код, але без адрес: кожен файл вважає, що починається з нуля, і не знає, де лежать чужі функції. Щоб отримати прошивку, компонувальник робить чотири речі:

1. **Збирає символи.** Для кожного файла з'ясовує, які імена він *визначає* і які йому *потрібні*. На кожне потрібне ім'я має знайтися рівно одне визначення.
2. **Складає секції.** Код з усіх файлів — разом, змінні — разом, за правилами зі скрипту компонувальника.
3. **Призначає адреси.** Тепер відомо, з якої адреси Flash починається `main`.
4. **Виконує переміщення.** Іде за списком порожніх місць і вписує в них справжні адреси.

Візьмімо проєкт із двох файлів: `main.c` і `agc.c` — автоматичне регулювання підсилення (АРП, AGC) приймача.
''')
n.code(r'''
project = {
'agc.h': """
#ifndef AGC_H
#define AGC_H
#include <stdint.h>
extern uint32_t agc_gain;              /* оголошення: змінна існує десь в іншому файлі */
int32_t agc_step(int32_t sample);      /* оголошення функції */
#endif
""",
'agc.c': """
#include "agc.h"
uint32_t agc_gain = 16;                /* визначення: тут для змінної виділяється пам'ять */
int32_t agc_step(int32_t sample)
{
    int32_t y = sample * (int32_t)agc_gain;
    if (y > 20000 && agc_gain > 1) agc_gain--;
    return y;
}
""",
'main.c': """
#include "stm32g4xx.h"
#include "agc.h"
volatile int32_t out;
int main(void)
{
    for (int i = 0; i < 20; i++) out = agc_step(2000);
    while (1) { __WFI(); }
}
"""}
two = build(project)
for name in ('main.c.o', 'agc.c.o'):
    t = [l.split() for l in sh(['arm-none-eabi-nm', name], cwd=two.dir).splitlines() if ' wm4.' not in l]      # wm4.* — службові записи про макроси від -g3
    print(f'{name:<9} визначає: {", ".join(x[-1] for x in t if x[-2] != "U"):<22} потребує: {", ".join(x[-1] for x in t if x[-2] == "U") or "—"}')
m = Board(two).run(ms=1); print('\nпісля 20 кроків: підсилення', m.var('agc_gain'), ', вихід', m.var('out'))
''', hidden=False)
n.md(r'''
Файл `main.c.o` потребує `agc_step`, а `agc.c.o` його визначає: компонувальник з'єднує ці кінці. Погляньмо на те саме місце програми до і після компонування.
''')
n.code(r'''
o = sh(['arm-none-eabi-objdump', '-dr', 'main.c.o'], cwd=two.dir).expandtabs(4); o = o[o.index('<main>:'):].splitlines()
k = next(i for i, l in enumerate(o) if 'R_ARM_THM_CALL' in l or 'R_ARM_THM_JUMP' in l)
print('main.c.o:'); print(o[k - 1]); print(o[k])
e = two.disasm('main', raw=True).splitlines(); print('\nfw.elf:'); print(next(l for l in e if '<agc_step>' in l))
a, b = two.symbols['main'][0] & ~1, two.symbols['agc_step'][0] & ~1; print(f'\nсимволи: main = 0x{a:08X}, agc_step = 0x{b:08X}')

ax = canvas(14.4, 4.4, (12.5, 4))
block(ax, .3, .4, 3.6, 3.2, '', BLUE); ax.text(2.1, 3.75, 'main.o', ha='center', fontsize=12, weight='bold')
block(ax, .5, 2.5, 3.2, .75, 'T  main', GREEN); block(ax, .5, 1.55, 3.2, .75, 'U  agc_step', RED); block(ax, .5, .6, 3.2, .75, 'bl  ????', ORANGE)
block(ax, 5.2, .4, 3.6, 3.2, '', BLUE); ax.text(7, 3.75, 'agc.o', ha='center', fontsize=12, weight='bold')
block(ax, 5.4, 1.55, 3.2, .75, 'T  agc_step', GREEN); block(ax, 5.4, 2.5, 3.2, .75, 'D  agc_gain', GREEN)
arrow(ax, (3.75, 1.92), (5.35, 1.92), RED); arrow(ax, (9.0, 2), (10.0, 2), text='ld', fs=12)
block(ax, 10.2, .4, 3.5, 3.2, '', VIOLET); ax.text(11.95, 3.75, 'firmware.elf', ha='center', fontsize=12, weight='bold')
block(ax, 10.4, 2.5, 3.1, .75, 'main:  bl agc_step', GREEN); block(ax, 10.4, 1.55, 3.1, .75, 'agc_step:', GREEN); block(ax, 10.4, .6, 3.1, .75, 'agc_gain (ОЗП)', GREEN)
arrow(ax, (13.5, 2.87), (13.5, 1.92), RED, connectionstyle='arc3,rad=-.45'); plt.show()
''')
n.md(r'''
До компонування в інструкції `bl` стояла заглушка, а поряд — запис `R_ARM_THM_CALL agc_step`. Після компонування в ній відстань до справжньої адреси функції. Літера `U` (undefined) у таблиці — не помилка для об'єктного файла, а запит. Помилкою він стає, коли відповіді не знайшлося.

### Дві помилки компонування <a class="anchor" id="link-errors"></a>

**Перша: ім'я потрібне, а визначення немає.** Файл `agc.c` забули додати до проєкту. Компілятор задоволений, бо оголошення в заголовку є, і скаржиться аж компонувальник. **Друга: визначень забагато.**
''')
n.code(r'''
print('▸ у проєкті немає agc.c'); try_build({k: v for k, v in project.items() if k != 'agc.c'})
print('\n▸ змінну визначено в заголовку, який під\'єднують два файли')
bad = dict(project); bad['agc.h'] = project['agc.h'].replace('extern uint32_t agc_gain; ', 'uint32_t agc_gain = 16;'); bad['agc.c'] = project['agc.c'].replace('uint32_t agc_gain = 16;', '')
try_build(bad);
''', hidden=False)
n.md(r'''
Читаємо так: *файл*, *функція*, *рядок*, де ім'я використано, і саме ім'я. Причини `undefined reference` майже завжди з цього списку: файл `.c` не додано до `CMakeLists.txt`; помилка в написанні імені; функція `static` в іншому файлі; не під'єднано бібліотеку (для `sqrtf` потрібен `-lm`).

У другому випадку змінну `agc_gain` поклали в заголовок без `extern`. Захист `#ifndef` тут не допомагає: він діє в межах *однієї* одиниці трансляції, а їх дві, і кожна отримала власну змінну з тим самим ім'ям. Правило: **у заголовку — `extern`, визначення — в одному файлі `.c`**.

### Слабкі символи

Іноді друге визначення навмисне. У файлі запуску всі обробники переривань оголошено **слабкими** й спрямовано на нескінченний цикл `Default_Handler`. Коли ви пишете у своєму файлі `void SysTick_Handler(void)`, компонувальник бачить звичайне (сильне) визначення та обирає його, не повідомляючи про конфлікт. Так само влаштовано зворотні виклики HAL (`__weak void HAL_GPIO_EXTI_Callback(…)`).

Зворотний бік: якщо помилитися в імені й написати `SysTick_Handlr`, жодної помилки не буде. Функція просто ніколи не викличеться, а переривання потрапить у `Default_Handler`. Тому імена обробників копіюють із файла запуску.

### Статичні бібліотеки та newlib-nano <a class="anchor" id="libs"></a>

Файл `libdsp.a` — це архів кількох файлів `.o`. Його створює `arm-none-eabi-ar`, а під'єднують прапорцями `-L.` (де шукати) та `-ldsp` (що саме). На відміну від звичайного `.o`, який компонувальник бере завжди, з архіву беруть **лише ті файли, що відповідають на поточні запити**. Зберімо прошивку «вручну», однією командою без CMake, і заодно порівняймо дві стандартні бібліотеки.
''')
n.code(r'''
d = tempfile.mkdtemp(); w = lambda name, t: open(f'{d}/{name}', 'w').write(t)
w('fir.c', 'int fir(int x) { static int z[32]; z[x & 31] = x; return z[0]; }\n')
w('fft.c', 'const int twiddle[512] = {1, 2, 3}; int fft(int x) { return twiddle[x & 511]; }\n')
w('main.c', '#include <stdio.h>\nint fir(int);\nchar text[32];\nint main(void) { snprintf(text, sizeof text, "level = %d", fir(5)); while (1) { } }\n')
GCC = ['arm-none-eabi-gcc', *CPU, '-Os', *DEF, *INC]
sh([*GCC, '-c', 'fir.c', 'fft.c'], cwd=d)                                   # окремі об'єктні файли
sh(['arm-none-eabi-ar', 'rcs', 'libdsp.a', 'fir.o', 'fft.o'], cwd=d)        # архів
common = [f'{FW}/startup_stm32g431xx.s', f'{FW}/Core/Src/system_stm32g4xx.c', f'{FW}/course/syscalls.c', f'-T{FW}/STM32G431XX_FLASH.ld', '-Wl,-Map=a.map']
for name, spec in (('newlib', []), ('newlib-nano', ['--specs=nano.specs'])):
    sh([*GCC, 'main.c', *common, '-L.', '-ldsp', *spec, '-o', 'a.elf'], cwd=d); s = sh(['arm-none-eabi-size', 'a.elf'], cwd=d).split()
    print(f'{name:<12} text = {s[6]:>6} {noun(s[6], "байт")}, data = {s[7]:>5}')
members = [x for x in ('fir.o', 'fft.o') if f'libdsp.a({x})' in open(d + '/a.map').read()]
print('з архіву libdsp.a у прошивку потрапили:', ', '.join(members))
try: sh([*GCC, '-L.', '-ldsp', 'main.c', *common, '--specs=nano.specs', '-o', 'a.elf'], cwd=d)
except BuildError as e: print('\nбібліотека ПЕРЕД main.c:\n' + clean(str(e)))
''', hidden=False)
n.md(r'''
Три спостереження:

- Одна функція `snprintf` забирає помітну частину Flash, а повна newlib у кілька разів більша за newlib-nano. Варіант nano спрощено: наприклад, `%f` у ньому вимкнено, доки ви не додасте прапорець `-u _printf_float` (ціну виміряємо в Лекції 6). Наш шаблон використовує nano: `--specs=nano.specs`.
- Файл `fft.o` з великою таблицею до прошивки не потрапив, бо його ніхто не просив.
- **Порядок має значення.** Компонувальник переглядає файли зліва направо. Коли архів стоїть першим, запиту на `fir` ще немає, тож нічого не береться, а потім уже пізно. Бібліотеки вказують **після** файлів, які ними користуються.
''')
n.md(n.box('mistake', 'прототип не збігається з визначенням', r'''
Компонувальник порівнює лише **імена**. Якщо в `main.c` вручну написано `int32_t agc_step(float);`, а у файлі `agc.c` функція приймає `int32_t`, усе з'єднається без жодного слова, але аргумент опиниться в іншому регістрі (S0 замість R0). Не пишіть прототипи вручну: під'єднуйте один заголовок `agc.h` і там, де функцію викликають, і **там, де її визначено**. Тоді невідповідність помітить компілятор.
'''))
n.questions('символи', [
    ('Чим оголошення змінної відрізняється від визначення?', '`extern uint32_t x;` лише повідомляє компілятору тип та ім\'я. `uint32_t x;` або `uint32_t x = 5;` виділяє пам\'ять. Оголошень може бути багато, визначення — рівно одне.'),
    ('`undefined reference to \'sqrtf\'`, хоча `#include <math.h>` є. Чому?', 'Заголовок дав лише оголошення. Код міститься в математичній бібліотеці `libm.a`, яку під\'єднує прапорець `-lm` наприкінці команди.'),
    ('Що буде, якщо у двох файлах є `static int counter;`?', 'Дві незалежні змінні. `static` робить символ видимим лише у своєму файлі, тож конфлікту немає.'),
    ('Ви написали обробник `TIM2_IRQhandler`, він не викликається, а програма зупинилася. Що сталося?', 'Ім\'я не збігається з `TIM2_IRQHandler`. У таблиці векторів лишився слабкий псевдонім `Default_Handler` — нескінченний цикл, у якому тепер і стоїть програма.')])

# ================================================================= 2
n.md(r'''
---

# Секції та скрипт компонувальника <a class="anchor" id="ld"></a>

''' + n.goals(['Передбачати, у якій секції та пам\'яті опиниться змінна, за її оголошенням',
               'Пояснювати, чому змінна з початковим значенням займає місце і у Flash, і в ОЗП',
               'Читати скрипт компонувальника свого проєкту та файл <code>.map</code>']) + n.concepts([
    ('Секція (section)', 'Іменована частина файла з однорідним вмістом: код, константи, змінні'),
    ('<code>.text</code>, <code>.rodata</code>', 'Машинний код і константи; лежать у Flash'),
    ('<code>.data</code>', 'Змінні з ненульовим початковим значенням; працюють в ОЗП, а початкові значення зберігаються у Flash'),
    ('<code>.bss</code>', 'Змінні, які починаються з нуля; у прошивці записано лише їхній розмір'),
    ('VMA (адреса виконання)', 'Адреса, за якою секція перебуває під час роботи програми'),
    ('LMA (адреса завантаження)', 'Адреса, за якою вміст секції записано у Flash'),
    ('Скрипт компонувальника', 'Текст <code>*.ld</code>, що описує пам\'ять кристала і правила розміщення секцій')]))
n.md(r'''
Після ввімкнення живлення в ОЗП — випадкові біти, а у Flash — те, що записав програматор. Звідси й поділ на секції: він відповідає на два запитання про кожен об'єкт програми — *чи змінюється він?* і *чи має він початкове значення?*

| Оголошення (глобальне) | Змінюється | Початкове значення | Секція | Flash | ОЗП |
|---|---|---|---|---|---|
| функція | ні | — | `.text` | так | ні |
| `const int16_t sine[256] = {…};` | ні | є | `.rodata` | так | ні |
| `int gain = 16;` | так | ненульове | `.data` | **так** | **так** |
| `int count;`, `int n = 0;` | так | нуль | `.bss` | ні | так |

Змінна в `.data` має **дві адреси**. Програма працює з нею в ОЗП (VMA), але початкове значення 16 треба десь зберегти, доки живлення вимкнено, — у Flash (LMA). Після скидання код запуску копіює його з LMA до VMA. Для `.bss` копія не потрібна: досить заповнити ділянку нулями.

### ⚙️ Де опинилася кожна змінна <a class="anchor" id="demo-place"></a>
''')
n.c('place', r'''
#include "stm32g4xx.h"

const int16_t  sine[64] = {0, 3212, 6393, 9512};   /* константи */
uint32_t       gain = 16;                          /* є початкове значення */
uint16_t       taps[4] = {100, 200, 200, 100};
uint32_t       count;                              /* починається з нуля */
int16_t        samples[128];
volatile int32_t out;

static int32_t mix(uint32_t i)
{
    static uint32_t calls;                         /* теж .bss: живе весь час, але видима лише тут */
    calls++;
    return (int32_t)(sine[i & 63] * gain) + samples[i & 127] + taps[i & 3];
}

int main(void)
{
    int32_t local = 0;                             /* регістр або стек: адреси в таблиці немає */
    while (1) { local += mix(count++); out = local; }
}
''')
n.code(r'''
p = fw['place']
def section_of(f, addr): return next((nm for nm, a, s, _ in f.sections if a <= addr < a + s), '?')
lma = p.symbols['_sidata'][0] - p.symbols['_sdata'][0]
print(f'{"ім’я":<14}{"байти":>6}  {"секція":<9}{"адреса під час роботи":<24}{"початкові значення у Flash"}')
for s in ('main', 'sine', 'gain', 'taps', 'count', 'samples', 'out'):
    a, z = p.symbols[s]; a &= ~1 if p.kind[s] == 'FUNC' else ~0; sec = section_of(p, a)
    print(f'{s:<14}{z:>6}  {sec:<9}0x{a:08X} {"(Flash)" if a < 0x20000000 else "(ОЗП)":<13}' + (f'0x{a + lma:08X}' if sec == '.data' else '—' if sec == '.bss' else 'там само'))

ax = canvas(14.6, 5.6, (12.5, 5))
ax.text(3.6, 5.3, 'Flash (0x0800 0000)', ha='center', fontsize=12, weight='bold'); ax.text(10.5, 5.3, 'ОЗП (0x2000 0000)', ha='center', fontsize=12, weight='bold')
for y, h, t, c in ((4.4, .6, '.isr_vector: таблиця векторів', VIOLET), (3.2, 1.2, '.text: код', BLUE), (2.4, .8, '.rodata: константи', GREEN), (1.6, .8, 'початкові значення .data  (LMA)', ORANGE), (.2, 1.4, 'вільно (0xFF)', '#94a3b8')): block(ax, 1.6, y, 4, h, t, c)
for y, h, t, c in ((4.4, .6, 'стек ↓', RED), (2.4, 2.0, 'вільно', '#94a3b8'), (1.9, .5, 'купа ↑', '#eab308'), (1.0, .9, '.bss: нулі', GRAY), (.2, .8, '.data  (VMA)', ORANGE)): block(ax, 8.5, y, 4, h, t, c)
arrow(ax, (5.65, 2.0), (8.45, .6), ORANGE); ax.text(7.2, 1.65, 'Reset_Handler\nкопіює', ha='center', va='bottom', fontsize=10, color=ORANGE)
for y, t in ((.2, '_sdata'), (1.0, '_edata, _sbss'), (1.9, '_ebss, _end'), (5.0, '_estack')): ax.text(12.6, y, t, fontsize=9.5, va='center', family='monospace')
ax.text(1.5, 2.4, '_sidata', fontsize=9.5, va='center', ha='right', family='monospace'); ax.set_title('Початок ОЗП унизу, кінець угорі; Flash показано від початку (вгорі) до кінця', fontsize=10, color=GRAY); plt.show()
''')
n.md(r'''
### Скрипт компонувальника по частинах <a class="anchor" id="script"></a>

Звідки `ld` знає, що Flash починається з `0x08000000`? Із файла `STM32G431XX_FLASH.ld`, який створив CubeMX. Читатимемо справжній файл проєкту.

**Частина 1. Пам'ять кристала.** Ім'я ділянки, права доступу (`r` — читати, `w` — писати, `x` — виконувати), початок і довжина.
''')
n.code(r'''
ld_part('MEMORY', '}'); print(); ld_part('_estack = ', 'of stack */')
''')
n.md(r'''
Рядок `_estack = …` створює символ, що дорівнює кінцю ОЗП: звідси починається стек. Останні два числа — мінімальні розміри купи й стека, які компонувальник має зарезервувати.

У STM32G431 ОЗП складається з трьох блоків: SRAM1 (16 КБ), SRAM2 (6 КБ) і CCM SRAM (10 КБ). Останній має ще й власну адресу `0x10000000`, але видимий також одразу після SRAM2, тому скрипт описує всі 32 КБ однією неперервною ділянкою.

**Частина 2. Код.** Крапка `.` — це *поточна адреса*, лічильник, який зростає в міру заповнення.
''')
n.code(r'''
ld_part('  .isr_vector :', '>FLASH'); print(); ld_part('  .text :', '>FLASH')
''')
n.md(r'''
- `.isr_vector` — перша, бо таблиця векторів має лежати на самому початку Flash: звідти ядро бере стек і адресу запуску.
- `KEEP(…)` означає «не викидати, навіть якщо ніхто не посилається». На таблицю векторів справді ніхто не посилається: її читає апаратура.
- `*(.text*)` — «з усіх файлів (`*`) узяти секції, ім'я яких починається з `.text`». Через `-ffunction-sections` функція `mix` лежить у секції `.text.mix`.
- `. = ALIGN(4);` — перейти до адреси, кратної 4.
- `>FLASH` — розмістити в ділянці FLASH.

**Частина 3. Змінні.** Тут найважливіший рядок файла.
''')
n.code(r'''
ld_part('  _sidata = LOADADDR', ';'); print(); ld_part('  .data :', 'AT> FLASH')
print(); ld_part('  .bss (NOLOAD)', '>RAM')
''')
n.md(r'''
`>RAM AT> FLASH` читається так: «адреса виконання — в RAM, а вміст зберігати у FLASH». Символи `_sdata`, `_edata`, `_sidata`, `_sbss`, `_ebss` не займають пам'яті (`_edata` і `_sbss` задано в сусідніх секціях `.tdata` і `.tbss`, яких тут не показано). Це просто числа, якими скрипт повідомляє коду запуску, що звідки копіювати й що обнуляти. У мові C їх оголошують як `extern uint32_t _sdata;` і беруть **адресу**: `&_sdata`.

Секція `.bss` має позначку `NOLOAD`: у файлі прошивки її вмісту немає.

**Частина 4. Перевірка запасу.** Секція `._user_heap_stack` нічого не містить, але займає місце під мінімальні купу та стек. Якщо `.data`, `.bss` і цей запас разом не вміщуються в ОЗП, компонувальник відмовиться збирати прошивку. Зверніть увагу: так перевіряється лише *мінімум*, який записано у скрипті. Скільки стека справді потрібно програмі, компонувальник не знає.

**Приклад.** Скільки пам'яті займає прошивка? Програма `arm-none-eabi-size` друкує `text`, `data`, `bss`, а потрібні суми треба скласти самостійно:

$$\text{Flash} = \text{text} + \text{data}, \qquad \text{ОЗП} = \text{data} + \text{bss} + \text{стек} + \text{купа}.$$

`data` входить в обидві суми: початкові значення — у Flash, самі змінні — в ОЗП.
''')
n.code(r'''
s = fw['place'].size(); print('  '.join(f'{k} = {s[k]}' for k in ('text', 'data', 'bss')), '  (bss — без запасу на стек і купу)')
print(f"Flash = {s['text']} + {s['data']} = {s['flash']} {noun(s['flash'], 'байт')},   ОЗП = {s['data']} + {s['bss']} = {s['ram']} {noun(s['ram'], 'байт')} + стек і купа")
memory_map(fw['place'], 'Прошивка place'); plt.show()
''')
n.md(r'''
### Карта пам'яті та файл .map <a class="anchor" id="map"></a>

Прапорець `-Wl,-Map=firmware.map` змушує компонувальник записати детальний звіт: кожна секція кожного файла, її адреса та розмір. Туди дивляться, коли треба з'ясувати:

- **хто з'їв пам'ять** — знайти найбільші розміри;
- **що лежить за адресою** в ОЗП, яку показав зневаджувач;
- **чому бібліотека потрапила у прошивку** — на початку файла записано, хто її «покликав»;
- **що викинуто** — розділ *Discarded input sections*.
''')
n.code(r'''
txt = fw['place'].map(); i = txt.index('\n.data '); print(txt[i + 1:txt.index('*(.RamFunc)', i)].rstrip()); print('  …')
gc, no = build(src['place']), build(src['place'], link='-Wl,--no-gc-sections')
print(f"\nFlash з --gc-sections: {gc.size()['flash']} {noun(gc.size()['flash'], 'байт')}; без нього: {no.size()['flash']} {noun(no.size()['flash'], 'байт')}")
top = sorted(((z, nm) for nm, (a, z) in no.symbols.items() if z), reverse=True)
print('викинуто, бо ніхто не викликає:', ', '.join([f'{nm} ({z} Б)' for z, nm in top if nm not in gc.symbols and no.kind[nm] == 'FUNC'][:7]), '…')
''')
n.md(r'''
Прапорці `-ffunction-sections` і `-Wl,--gc-sections` працюють у парі. Перший кладе кожну функцію в окрему секцію, другий починає з `Reset_Handler` і таблиці векторів, проходить за всіма посиланнями й викидає секції, до яких не дістався. Без першого прапорця всі функції файла лежали б в одній секції `.text`, і через одну потрібну залишалися б усі. Завдяки цій парі можна без вагань додавати до проєкту весь HAL: у прошивку ввійде лише використане.

### 🔬 Одне слово const <a class="anchor" id="demo-const"></a>

Таблиця з відліків синуса для синтезатора частоти. Змінюйте довжину та спосіб оголошення; після кожної зміни прошивка збирається заново. Порівняйте, скільки ОЗП займає та сама таблиця з `const` і без нього. Коли ОЗП не вистачить, побачите справжнє повідомлення компонувальника.
''')
n.code(r'''
def const_demo(N=1024, kind='… = {…}'):
    init = '= {1, 2, 3}' if '{' in kind else ''; q = 'const ' if 'const' in kind else ''
    s = f'#include "stm32g4xx.h"\n{q}int16_t wave[{N}] {init};\nvolatile int32_t out;\nint main(void)\n{{\n    uint32_t i = 0;\n    while (1) {{ {"" if q else f"wave[(i + 1) % {N}u]++; "}out = wave[i++ % {N}u]; }}\n}}\n'
    try: f = build(s)
    except BuildError as e: print(s.splitlines()[1], '\n'); print(clean(str(e))); return
    z = f.size(); print(s.splitlines()[1], f"   →  Flash {z['flash']} {noun(z['flash'], 'байт')}, ОЗП {z['ram']} {noun(z['ram'], 'байт')}"); memory_map(f); plt.show()
interact(const_demo, N=widgets.SelectionSlider(options=[256, 1024, 4096, 8192, 16384], value=1024, description='відліків', continuous_update=False),
         kind=widgets.ToggleButtons(options=['const … = {…}', '… = {…}', 'без значень'], value='… = {…}', description='оголошення'));
''')
n.md(n.box('mistake', 'таблиця без const', r'''
Шрифт для дисплея, таблиця синусів, рядки меню, коефіцієнти фільтра не змінюються під час роботи. Якщо забути `const`, вони потрапляють у `.data` і займають місце **двічі**: у Flash і в ОЗП, якого вчетверо менше. Прошивка працюватиме, доки одного дня не з'явиться `region 'RAM' overflowed`. Для масиву вказівників на рядки потрібні два `const`: `const char *const menu[] = {…};` — перший стосується символів, другий — самого масиву.
'''))
n.questions('секції та скрипт', [
    ('У якій секції буде `static uint8_t rx[256];` усередині функції?', 'У `.bss`: змінна `static` існує весь час роботи, а початкового значення не має. Без `static` масив був би у стеку і зникав би після повернення з функції.'),
    ('`size` показав text = 20 000, data = 1 000, bss = 9 000. Скільки зайнято Flash і ОЗП?', 'Flash: 21 000 байтів. ОЗП: 10 000 байтів плюс стек і купа.'),
    ('Чому таблицю векторів треба захистити словом `KEEP`?', 'З програми на неї немає жодного посилання: її читає ядро. Без `KEEP` прапорець `--gc-sections` викинув би її як непотрібну.'),
    ('Що означає `>RAM AT> FLASH`?', 'Секція працює за адресою в ОЗП (VMA), а її вміст записано у Flash (LMA). Копіює його код запуску.')])

# ================================================================= 3
n.md(r'''
---

# Запуск: від скидання до main() <a class="anchor" id="startup"></a>

''' + n.goals(['Описувати дії апаратури й коду запуску між скиданням і першим рядком <code>main()</code>',
               'Знаходити в таблиці векторів адресу обробника',
               'Пояснювати, чому без коду запуску глобальні змінні містять випадкові числа']) + n.concepts([
    ('Таблиця векторів (vector table)', 'Масив адрес на початку Flash: початкове значення SP, адреса <code>Reset_Handler</code>, далі адреси обробників'),
    ('<code>Reset_Handler</code>', 'Перша функція, яку виконує ядро; у проєкті — файл <code>startup_stm32g431xx.s</code>'),
    ('<code>SystemInit()</code>', 'Мінімальне налаштування ядра (зокрема, дозвіл FPU) до запуску програми'),
    ('Код запуску (startup code)', 'Дії, після яких мова C «починає працювати»: стек, <code>.data</code>, <code>.bss</code>')]))
n.md(r'''
Стандарт C обіцяє: коли починається `main()`, глобальна змінна `gain` дорівнює 16, а `count` — нулю. На комп'ютері про це дбає операційна система. На мікроконтролері її немає, тож обіцянку виконує прошивка.

### Таблиця векторів <a class="anchor" id="vectors"></a>

Після скидання ядро Cortex-M4 робить без жодної інструкції дві дії: читає перше слово таблиці векторів у регістр SP і друге — у PC. Прочитаймо таблицю так, як її бачить ядро: з початку файла `.bin`.
''')
n.code(r'''
image = fw['place'].bin()
print(f'{"адреса":<12}{"вміст":<13}{"що це"}')
for i in range(16):
    v = struct.unpack_from('<I', image, 4*i)[0]
    print(f'0x{0x08000000 + 4*i:08X}  0x{v:08X}   ' + ('початкове значення SP (_estack)' if i == 0 else 'зарезервовано' if v == 0 else f'{exc_name(i)} → {fw["place"].where(v & ~1).split("+0x0")[0]}'))
print(f'… далі вектори переривань периферії; усього таблиця займає {fw["place"].sections[0][2]} {noun(fw["place"].sections[0][2], "байт")}\n')
st = open(f'{FW}/startup_stm32g431xx.s', encoding='utf-8').read(); i = st.index('\nReset_Handler:'); print('\n'.join(l.expandtabs(4) for l in st[i + 1:st.index('.size', i)].splitlines() if l.strip()))
''')
n.md(r'''
Адреси обробників непарні через ознаку Thumb у молодшому біті. Більшість векторів веде до `Default_Handler`, бо у програмі для них немає обробників.

Під таблицею надруковано тіло `Reset_Handler` із файла `startup_stm32g431xx.s`. Його написано асемблером, і читати його після Лекції 4 нескладно:

| Крок | Що робить | Чому саме тут |
|---|---|---|
| 1 | `ldr r0, =_estack`, `mov sp, r0` | стек потрібен для будь-якого виклику функції. Ядро вже завантажило SP, але рядок корисний, якщо сюди перейшли з власного завантажувача |
| 2 | `bl SystemInit` | дозвіл доступу до FPU: без нього перша ж інструкція з `float` спричинить виняток |
| 3 | цикл `CopyDataInit` | копіює слова з `_sidata` (Flash) у `_sdata … _edata` (ОЗП) |
| 4 | цикл `FillZerobss` | записує нулі в `_sbss … _ebss` |
| 5 | `bl __libc_init_array` | викликає конструктори C++ і функції з `__attribute__((constructor))` |
| 6 | `bl main` | ваша програма |
| 7 | `LoopForever` | якщо `main()` повернеться, ядро лишиться тут, а не побіжить далі випадковою пам'яттю |

Зауважте: у кроці 2 змінні ще **не ініціалізовані**. Тому `SystemInit()` не має ними користуватися.

### 🔬 Reset_Handler крок за кроком <a class="anchor" id="demo-reset"></a>

Заповнімо ОЗП випадковими бітами, як після ввімкнення живлення, і запишімо кожне звернення коду запуску до пам'яті. Рухайте повзунок: кожен крок — один запис у пам'ять.
''')
n.c('boot', r'''
#include "stm32g4xx.h"

uint32_t gain = 16;
uint32_t freq = 433920000;
uint16_t taps[4] = {100, 200, 200, 100};
uint32_t count;
int16_t  samples[8];
volatile uint32_t sum;

int main(void)
{
    sum = gain + freq + taps[0] + count + (uint32_t)samples[0];
    while (1) { __WFI(); }
}
''')
n.code(r'''
def trace_boot(f, us=60, size=0x400, seed=1):
    """Виконати прошивку з випадковим вмістом ОЗП і записати всі записи в його початок: (адреса, байтів, значення, функція)."""
    m = Board(f); ram0 = np.random.default_rng(seed).integers(0, 256, size, dtype=np.uint8).tobytes(); m.uc.mem_write(0x20000000, ram0); log = []
    m.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, t, a, k, v, _: log.append((a, k, v & (1 << 8*k) - 1, f.where(uc.reg_read(A.UC_ARM_REG_PC)).split('+')[0])), None, 0x20000000, 0x20000000 + size - 1)
    m.run(us=us); return m, ram0, log
bt = fw['boot']; bm, bram0, bsteps = trace_boot(bt)
bwords, bdata = (bt.symbols['_ebss'][0] - 0x20000000)//4, (bt.symbols['_edata'][0] - 0x20000000)//4
bname = {}
for s_, (a_, z_) in bt.symbols.items():
    if s_[0] != '_' and bt.kind[s_] == 'OBJECT' and 0x20000000 <= a_ < 0x20000000 + 4*bwords:
        v_ = bm.var(s_); el = z_//len(v_) if isinstance(v_, list) else z_
        for q_ in range(max(z_//4, 1)): bname[(a_ - 0x20000000)//4 + q_] = s_ + (f'[{4*q_//el}], [{4*q_//el + 1}]' if isinstance(v_, list) and el == 2 else '')

def boot_step(k=0):
    ram = bytearray(bram0); who = {}
    for a, z, v, fn in bsteps[:k]: ram[a - 0x20000000:a - 0x20000000 + z] = v.to_bytes(z, 'little'); who[(a - 0x20000000)//4] = fn
    col = 6; rows = math.ceil(bwords/col); fig, ax = plt.subplots(figsize=(12, .95*rows + .6)); ax.axis('off'); ax.grid(False)
    for i in range(bwords):
        x, y = i % col, -(i//col); v = struct.unpack_from('<I', ram, 4*i)[0]
        c = '#cbd5e1' if i not in who else BLUE if who[i] == 'main' else ORANGE if i < bdata else GREEN
        ax.add_patch(patches.Rectangle((x, y), .95, .85, fc=c, alpha=.3, ec='none')); now_ = k and (bsteps[k - 1][0] - 0x20000000)//4 == i
        ax.add_patch(patches.Rectangle((x, y), .95, .85, fc='none', ec=RED if now_ else c, lw=2.5 if now_ else 1.2))
        ax.text(x + .475, y + .57, f'{v:08X}', ha='center', va='center', family='monospace', fontsize=11); ax.text(x + .475, y + .22, bname.get(i, 'службова'), ha='center', va='center', fontsize=9)
    ax.set_xlim(-.05, col); ax.set_ylim(-rows + .9, 1)
    ax.set_title('ОЗП після ввімкнення живлення: випадкові біти' if k == 0 else f'Крок {k}: {bsteps[k-1][3]} записує 0x{bsteps[k-1][2]:X} за адресою 0x{bsteps[k-1][0]:08X}', fontsize=12); plt.show()
print('оранжеві — .data скопійовано з Flash, зелені — .bss заповнено нулями, сині — записала main(), сірі — ще сміття')
interact(boot_step, k=widgets.IntSlider(value=bdata + 2, min=0, max=len(bsteps), description='крок', continuous_update=False));
''')
n.md(r'''
Скільки часу це забирає? Обидва цикли обробляють по одному слову, отже, час зростає лінійно з розміром змінних: $t = (N_{data}k_1 + N_{bss}k_2)/f_{CPU}$. Знайдімо коефіцієнт $k_2$ за двома вимірюваннями і перевірмо прогноз на третьому.
''')
n.code(r'''
print('Результат запуску: gain =', bm.var('gain'), ' freq =', bm.var('freq'), ' taps =', bm.var('taps'), ' count =', bm.var('count'), '\nsum =', bm.var('sum'), '| очікувана сума', 16 + 433920000 + 100)
def t_main(N):
    """Кількість тактів від скидання до входу в main()."""
    g = build('#include "stm32g4xx.h"\nuint32_t big[WORDS]; volatile uint32_t r; int main(void) { r = big[r & 3]; while (1) { __WFI(); } }\n', defs=[f'WORDS={N}']); b = Board(g); hit = []
    b.uc.hook_add(UC_HOOK_CODE, lambda *a: hit.append(b.cycles), None, g.symbols['main'][0] & ~1, g.symbols['main'][0] & ~1); b.run(ms=5); return hit[0]
c1, c2, c3 = t_main(256), t_main(4096), t_main(2048); k2 = (c2 - c1)/(4096 - 256); pred = c1 + k2*(2048 - 256)
print(f'\nОбнулення: {k2:.1f} такту на слово. Прогноз для 2048 слів: {pred:.0f} {noun(pred, "такт")}, виміряно {c3}, відхилення {pred/c3 - 1:+.2%}')
print(f'Масив 16 КБ відкладає main() на {c2/16e6*1e3:.2f} мс (ядро ще працює від HSI 16 МГц)')
''')
n.md(r'''
Час до `main()` невеликий, але не нульовий. Це важливо, коли вивід керує силовим ключем або передавачем: доки програма не налаштувала порт, вивід нікуди не подає рівня, і його має задавати зовнішній резистор.

### ⚙️ Що буде без коду запуску <a class="anchor" id="demo-noinit"></a>

Щоб переконатися, що ці кроки не формальність, замінімо `Reset_Handler` власним. Він слабкий символ, тож наше визначення переможе. Перший варіант одразу викликає `main()`, другий робить усе як слід, але мовою C.
''')
n.c('myreset', r'''
#include "stm32g4xx.h"

extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss;     /* символи зі скрипту компонувальника */

uint32_t gain = 16;
uint32_t count;
volatile uint32_t seen_gain, seen_count;

int main(void)
{
    seen_gain = gain;
    seen_count = ++count;
    while (1) { __WFI(); }
}

void Reset_Handler(void)
{
    SystemInit();                                              /* до копіювання: вмикає FPU */
#ifdef WITH_INIT
    const uint32_t *from = &_sidata;
    for (uint32_t *p = &_sdata; p < &_edata; ) *p++ = *from++;     /* .data: Flash -> ОЗП */
    for (uint32_t *p = &_sbss;  p < &_ebss;  ) *p++ = 0;           /* .bss: нулі */
#endif
    main();
    while (1) { }
}
''')
n.code(r'''
for name, defs in (('одразу main()', []), ('з копіюванням і обнуленням', ['WITH_INIT'])):
    for power_on in (1, 2):
        m, *_ = trace_boot(build(src['myreset'], defs=defs), us=100, seed=power_on)
        print(f'{name:<28} увімкнення {power_on}: gain = {m.var("seen_gain"):>10}, count = {m.var("seen_count"):>10}')
''', hidden=False)
n.md(r'''
Без коду запуску змінні містять сміття, і щоразу інше. Тепер зрозуміло, чому файл запуску є в кожному проєкті STM32, а його імена `_sdata`, `_ebss` мають точно збігатися з іменами у скрипті.

Зверніть увагу ще на одну річ: після скидання кнопкою, без вимкнення живлення, ОЗП зберігає старі значення. Програма з помилкою ініціалізації може «працювати» після скидання і не працювати після справжнього ввімкнення. Тому перевіряйте пристрій, вимикаючи живлення.
''')
n.md(n.box('practice', 'змінна, що переживає скидання', r'''
Інколи ініціалізація заважає: після перезапуску від сторожового таймера хочеться знати, що сталося. Для цього змінну кладуть в окрему секцію з позначкою `NOLOAD`, якої код запуску не торкається:

```c
__attribute__((section(".noinit"))) uint32_t last_error;   /* + секція .noinit (NOLOAD) >RAM у скрипті */
```

Після ввімкнення живлення там випадкове число, тому поряд зберігають контрольне значення («магічне число» або CRC), щоб відрізнити справжній запис від сміття. Причину скидання додатково показує регістр `RCC->CSR`.
'''))
n.questions('запуск', [
    ('Які два слова ядро читає першими після скидання?', 'За адресою початку таблиці векторів — початкове значення SP, наступне слово — адресу `Reset_Handler` для PC.'),
    ('Чому `SystemInit()` не може покладатися на глобальну змінну з початковим значенням?', 'Її викликають до копіювання `.data`: у змінній ще випадкові біти, а згодом копіювання перезапише й те, що функція туди поклала.'),
    ('Що станеться, коли `main()` виконає `return`?', 'Керування повернеться в `Reset_Handler`, а там — нескінченний цикл `LoopForever`. Переривання при цьому далі працюють.'),
    ('Програма запускається після скидання кнопкою, але не після ввімкнення живлення. Що підозрювати?', 'Використання неініціалізованої пам\'яті (наприклад, `.noinit` без перевірки) або зовнішній пристрій, якому після подання живлення потрібна пауза перед першим зверненням.')])

# ================================================================= 4
n.md(r'''
---

# Стек і купа <a class="anchor" id="stack"></a>

''' + n.goals(['Пояснювати, що зберігається у стеку і чому він росте донизу',
               'Вимірювати найбільшу глибину стека заповненням і порівнювати її зі статичною оцінкою',
               'Розпізнавати ознаки переповнення стека й обирати заходи проти нього']) + n.concepts([
    ('Стек (stack)', 'Пам\'ять для адрес повернення, збережених регістрів і локальних змінних; росте від <code>_estack</code> донизу'),
    ('Кадр стека (stack frame)', 'Частина стека, яку займає один виклик функції'),
    ('Купа (heap)', 'Пам\'ять, яку видає <code>malloc()</code>; починається після <code>.bss</code> і росте догори'),
    ('Заповнення (stack painting)', 'Запис відомого числа в усю вільну пам\'ять, щоб потім побачити, докуди дійшов стек'),
    ('Переповнення стека (stack overflow)', 'Стек дістався до змінних і затирає їх')]))
n.md(r'''
Кожен виклик функції бере зі стека місце на локальні змінні та регістри, які треба зберегти, а повернення віддає його. Найбільша потрібна глибина — це найдовший ланцюжок викликів плюс переривання, які можуть трапитися в його кінці:

$$S_{max} = \max_{\text{ланцюжки}} \sum_i S_i \;+\; \sum_{\text{рівні вкладення}} \left(S_{ISR} + S_{вхід}\right),$$

де $S_{вхід}$ — кадр, який апаратура зберігає під час входу в переривання: 32 байти, а якщо програма користується FPU — 104 байти (і, можливо, ще 4 на вирівнювання).

Компілятор повідомляє внесок кожної функції: прапорець `-fstack-usage` створює файл `.su`. У шаблоні STM32_C_Template цей прапорець уже ввімкнено.

### ⚙️ Вимірювання глибини стека <a class="anchor" id="demo-paint"></a>

Статична оцінка не враховує бібліотек і викликів через вказівники на функції. Тому глибину ще й вимірюють: на початку програми заповнюють вільну пам'ять числом `0xC5C5C5C5`, а потім шукають, де воно вціліло.
''')
n.c('paint', r'''
#include "stm32g4xx.h"
#define PAINT 0xC5C5C5C5u
#define KEEP  __attribute__((noipa))

extern uint32_t _end, _estack;
volatile uint32_t used;                    /* виміряна глибина, байти */
volatile int32_t  result;

static void stack_paint(void)              /* від кінця .bss майже до поточної вершини стека */
{
    uint32_t top = __get_MSP() - 32;
    for (uint32_t *p = &_end; (uint32_t)p < top; p++) *p = PAINT;
}

static uint32_t stack_used(void)           /* перше знизу слово, яке хтось змінив */
{
    const uint32_t *p = &_end;
    while (*p == PAINT) p++;
    return (uint32_t)&_estack - (uint32_t)p;
}

KEEP int32_t spectrum(const int16_t *x)    /* великий локальний масив */
{
    volatile int32_t tmp[64];
    int32_t s = 0;
    for (int i = 0; i < 64; i++) tmp[i] = x[i % 16] * i;
    for (int i = 0; i < 64; i++) s += tmp[63 - i] >> 4;
    return s;
}

KEEP int32_t receive(void)
{
    int16_t frame[16];
    for (int i = 0; i < 16; i++) frame[i] = (int16_t)(i * 100);
    return spectrum(frame) + frame[3];
}

int main(void)
{
    stack_paint();
    result = receive();
    used = stack_used();
    while (1) { __WFI(); }
}
''', '-Os -fstack-usage')
n.code(r'''
pf = fw['paint']; su = {l.split('\t')[0].split(':')[-1]: int(l.split('\t')[1]) for l in open(pf.dir + '/' + next(x for x in os.listdir(pf.dir) if x.endswith('.su')))}
m = Board(pf); low = [0x20008000]
m.uc.hook_add(UC_HOOK_CODE, lambda uc, a, s, _: low.__setitem__(0, min(low[0], uc.reg_read(A.UC_ARM_REG_SP))), None, 0x08000000, 0x0801FFFF); m.run(ms=10)
print('Статична оцінка (файл .su):'); [print(f'   {k:<10}{su[k]:>5} {noun(su[k], "байт")}') for k in ('main', 'receive', 'spectrum')]
est = sum(su[k] for k in ('main', 'receive', 'spectrum')); true = 0x20008000 - low[0]
print(f'   ланцюжок main → receive → spectrum: {est} {noun(est, "байт")}\nЗаповнення показало: {m.var("used")} {noun(m.var("used"), "байт")}\nНайменше значення SP в емуляторі: {true} {noun(true, "байт")} від вершини; відхилення оцінки {est/true - 1:+.1%}')
''')
n.md(r'''
Усі способи дають близькі числа. Заповнення може показати трохи менше, якщо місце зарезервовано, але до його краю програма нічого не записала. На практиці до виміряного значення додають запас і обов'язково вимірюють **після** того, як програма пройшла найважчі режими з усіма перериваннями.

### ⚙️ Переповнення стека <a class="anchor" id="demo-overflow"></a>

Між стеком і змінними немає жодної стіни. Нехай великий журнал займає більшу частину ОЗП, а рекурсивна функція (обхід дерева меню, розбір вкладених команд) заходить усе глибше.
''')
n.c('overflow', r'''
#include "stm32g4xx.h"

uint32_t log_buf[7400];                     /* журнал: майже 29 КБ */
volatile uint32_t intact;

__attribute__((noipa)) uint32_t parse(uint32_t level)
{
    volatile uint32_t text[16];             /* 64 байти локальних даних на кожному рівні */
    for (int i = 0; i < 16; i++) text[i] = 0xBAD00000u + level;
    uint32_t r = (level > 1) ? parse(level - 1) : 0;
    return r + text[level & 15];
}

int main(void)
{
    uint32_t n = 0;
    for (int i = 0; i < 7400; i++) log_buf[i] = 0x600D600D;
    parse(DEPTH);
    for (int i = 0; i < 7400; i++) n += (log_buf[i] == 0x600D600D);   /* скільки слів журналу вціліло */
    intact = n;
    while (1) { __WFI(); }
}
''', '-Os -DDEPTH=10')
n.code(r'''
s = fw['overflow'].size(); print(f'ОЗП зайнято: {s["ram"]} {noun(s["ram"], "байт")}, на стек лишається {32768 - s["ram"]} {noun(32768 - s["ram"], "байт")}\n')
D, bad_ = [10, 20, 30, 40, 45, 50, 60, 70], []
for d_ in D:
    m = Board(build(src['overflow'], defs=[f'DEPTH={d_}'])).run(ms=30); bad_.append(7400 - m.var('intact'))
    print(f'глибина {d_:>3}: пошкоджено слів журналу {bad_[-1]:>4};  HardFault: {"так" if m.log else "ні"}')
lg = m.var('log_buf'); i = next(k for k, v in enumerate(lg) if v != 0x600D600D); print('\nперші пошкоджені слова журналу:', *[f'[{i + j}] = 0x{lg[i + j]:08X}' for j in range(4)], sep='\n   ')
fig, ax = plt.subplots(figsize=(8, 3.3)); ax.bar([str(x) for x in D], bad_, color=[RED if b else GREEN for b in bad_]); ax.set_xlabel('Глибина рекурсії'); ax.set_ylabel('Зіпсовані слова'); ax.set_title('Стек мовчки затирає журнал'); ax.grid(axis='x', visible=False); plt.show()
''')
n.md(r'''
Найгірше в цьому досліді — **відсутність** помилки. HardFault не стався, програма «працює», лише в журналі з'явилися чужі дані. У справжньому пристрої на місці журналу можуть бути коефіцієнти фільтра чи вказівник на функцію, і наслідок проявиться згодом, зовсім в іншому місці.

Як захиститися:

- не робити великих локальних масивів: `static` або глобальний буфер одразу видно у звіті `size`;
- уникати рекурсії, а `printf` з `%f` не викликати з глибоких функцій і переривань;
- збільшити `_Min_Stack_Size` у скрипті до виміряного значення з запасом: тоді нестачу ОЗП помітить компонувальник;
- залишити на межі стека контрольне слово й перевіряти його в основному циклі;
- поставити захисну ділянку модулем MPU: запис у неї одразу спричинить виняток.

### Купа

`malloc()` у newlib просить пам'ять у функції `_sbrk()` (файл `syscalls.c` нашої бібліотеки, `sysmem.c` у шаблоні). Та пересуває межу купи догори від `_end` і відмовляє, коли межа наближається до резерву стека. У мікроконтролерах купу використовують обережно або не використовують зовсім:

- час виконання `malloc()` непередбачуваний;
- після багатьох виділень і звільнень різного розміру пам'ять **фрагментується**: сумарно вільно 4 КБ, а суцільного шматка на 1 КБ немає;
- забуте `free()` проявиться через тиждень роботи.

Коли розміри буферів відомі наперед, їх оголошують статично. Якщо купа все ж потрібна, пам'ять виділяють один раз під час запуску й **завжди** перевіряють результат на `NULL`.
''')
n.md(n.box('mistake', 'адреса локальної змінної після повернення', r'''
```c
uint8_t *make_frame(void)
{
    uint8_t frame[8] = {0x55, 0xAA};
    return frame;                    /* кадр стека вже віддано */
}
```

Після повернення місце належить наступному виклику або перериванню, яке зітре вміст будь-якої миті. Компілятор попереджає: `function returns address of local variable`. Буфер має надати той, хто викликає: `void make_frame(uint8_t *out)`. Та сама помилка, але без попередження, — віддати локальний масив DMA і вийти з функції, не дочекавшись кінця передавання.
'''))
n.questions('стек і купа', [
    ('Чому стек і купа ростуть назустріч одне одному?', 'Вони займають одну вільну ділянку з двох кінців. Доки сума їхніх розмірів менша за ділянку, наперед ділити її не потрібно.'),
    ('Прошивка займає 30 КБ ОЗП з 32 КБ і збирається без помилок. Чи це добре?', 'Компонувальник перевірив лише мінімум зі скрипту. На стек лишається 2 КБ; чи вистачить, покаже вимірювання під навантаженням. Один `printf` може забрати кілька сотень байтів.'),
    ('Як за допомогою заповнення дізнатися запас стека?', 'Порахувати слова `0xC5C5C5C5`, що вціліли між `_end` і найнижчою точкою, якої дістався стек.'),
    ('Чому переповнення стека рідко спричиняє HardFault одразу?', 'Адреси під стеком — звичайна ОЗП зі змінними, запис туди дозволено. Виняток виникне лише тоді, коли зіпсовану адресу використають або стек вийде за початок ОЗП.')])

# ================================================================= 5
n.md(r'''
---

# Файли прошивки та запис у Flash <a class="anchor" id="files"></a>

''' + n.goals(['Обирати між форматами ELF, BIN та HEX',
               'Розшифровувати рядок Intel HEX і перевіряти його контрольну суму',
               'Пояснювати, як прошивка потрапляє у Flash через SWD і через системний завантажувач',
               'Додавати до скрипту компонувальника власну секцію']) + n.concepts([
    ('ELF', 'Повний файл: код, адреси, символи, налагоджувальна інформація'),
    ('BIN', 'Лише байти Flash підряд, без адрес'),
    ('Intel HEX', 'Текстовий файл: байти разом з адресами й контрольними сумами'),
    ('SWD (Serial Wire Debug)', 'Двопровідний інтерфейс налагодження: SWDIO (PA13) та SWCLK (PA14)'),
    ('ST-Link', 'Програматор-зневаджувач; на платі NUCLEO його вже встановлено'),
    ('Системний завантажувач (bootloader)', 'Програма виробника в окремій пам\'яті МК, яка приймає прошивку через UART, USB та інші інтерфейси'),
    ('Сторінка Flash', 'Найменша ділянка, яку можна стерти: у STM32G431 — 2 КБ')]))
n.md(r'''
Компонувальник створив ELF. Для мікроконтролера він завеликий і складний: там таблиці імен, відповідність рядків, розміри секцій. У кристал треба записати лише вміст Flash, тому `objcopy` робить із нього простіші файли.

| | ELF | BIN | HEX |
|---|---|---|---|
| Вміст | код, адреси, символи, налагоджувальна інформація | самі байти | байти й адреси текстом |
| Адреса запису | усередині | треба знати окремо (0x08000000) | усередині |
| Проміжки між секціями | не займають місця | заповнюються | не займають місця |
| Для чого | налагодження, OpenOCD, аналіз | оновлення через власний завантажувач | передавання на виробництво |
''')
n.code(r'''
hexf = fw['place']; b, h = hexf.bin(), hexf.hex()
print(f"ELF: {os.path.getsize(hexf.elf):>7} {noun(os.path.getsize(hexf.elf), 'байт')}\nBIN: {len(b):>7} {noun(len(b), 'байт')}  (text + data = {hexf.size()['flash']})\nHEX: {len(h):>7} {noun(len(h), 'символ')}, {len(h.splitlines())} {noun(len(h.splitlines()), 'рядок')}\n")
print('початок BIN:', b[:16].hex(' ')); print('початок і кінець HEX:'); print(*h.splitlines()[:3], '…', *h.splitlines()[-2:], sep='\n')
''')
n.md(r'''
### 🔬 Рядок Intel HEX <a class="anchor" id="demo-hex"></a>

Кожен рядок — двокрапка і пари шістнадцяткових цифр: `:` `LL` `AAAA` `TT` `DD…DD` `CC`

- `LL` — кількість байтів даних;
- `AAAA` — молодші 16 бітів адреси;
- `TT` — тип: `00` — дані, `01` — кінець файла, `04` — старші 16 бітів адреси для наступних рядків, `05` — адреса запуску;
- `CC` — контрольна сума: таке число, щоб сума **всіх** байтів рядка разом із ним ділилася на 256:

$$CC = \left(256 - \Big(\sum \text{байтів}\Big) \bmod 256\right) \bmod 256.$$

**Приклад.** Перший рядок файла: `:020000040800F2`. Тут 2 байти даних, тип 04, дані `0800`, отже, старша половина адреси — `0x0800`, і наступні рядки почнуться з `0x08000000`. Сума: $02 + 00 + 00 + 04 + 08 + 00 = \text{0E}_{16} = 14$, $256 - 14 = 242 = \text{F2}_{16}$. Збігається.

Оберіть рядок і «зіпсуйте» один біт, наче під час передавання сталася помилка.
''')
n.code(r'''
hexl = hexf.hex().splitlines(); TYPES = {0: 'дані', 1: 'кінець файла', 4: 'старша частина адреси', 5: 'адреса запуску'}
def hex_demo(row=1, corrupt=False):
    r = bytearray.fromhex(hexl[row][1:])
    if corrupt: r[4 if r[0] else 1] ^= 0x10
    LL, addr, T, data, cc_ = r[0], r[1] << 8 | r[2], r[3], r[4:-1], r[-1]; calc = -sum(r[:-1]) & 0xFF
    up = next((int(l[9:13], 16) for l in hexl[row::-1] if l[7:9] == '04'), 0)
    print(':' + r.hex().upper()); print(f'  LL = {LL:02X} → байтів даних: {LL}\n  AAAA = {addr:04X}' + (f' → повна адреса 0x{up << 16 | addr:08X}' if T == 0 else '') + f'\n  TT = {T:02X} → {TYPES[T]}')
    if T == 0: print('  дані:', data.hex(' '), '\n  як слова:', *[f'0x{x:08X}' for x in struct.unpack(f'<{len(data)//4}I', data[:len(data)//4*4])])
    if T == 5: v = int.from_bytes(data, 'big'); print(f'  0x{v:08X} = {hexf.where(v & ~1)}')
    print(f'  CC у рядку = {cc_:02X}, обчислено = {calc:02X} →', 'рядок цілий' if calc == cc_ else 'ПОМИЛКА: рядок пошкоджено, запис зупиняють')
interact(hex_demo, row=widgets.IntSlider(value=1, min=0, max=len(hexl) - 1, description='рядок'), corrupt=widgets.Checkbox(value=False, description='зіпсувати один біт'));
''')
n.md(r'''
Перші слова даних — уже знайома таблиця векторів: `_estack` і адреса `Reset_Handler`.

### Способи запису та режими запуску <a class="anchor" id="flash"></a>

Flash не можна переписати, як ОЗП. Після стирання всі біти дорівнюють 1 (байти `0xFF`), запис уміє лише перетворювати 1 на 0, а стирають одразу цілу сторінку — 2 КБ. Записують порціями по 64 біти, до яких апаратура додає код виправлення помилок (ECC). Кількість циклів стирання обмежена (див. datasheet), тому Flash не використовують як змінну.
''')
n.code(r'''
ax = canvas(14, 4.7, (12.5, 4.3))
block(ax, .2, 2.6, 2.6, 1.3, 'Комп\'ютер\nOpenOCD, GDB,\nCubeProgrammer', GRAY, 9.5); block(ax, 4.6, 2.6, 2.2, 1.3, 'ST-Link\n(на платі)', BLUE)
block(ax, 9.2, .3, 4.6, 3.9, '', VIOLET, fill=.05); ax.text(11.5, 4.35, 'STM32G431', ha='center', fontsize=11, weight='bold')
block(ax, 9.4, 2.9, 1.5, .9, 'SWD', BLUE); block(ax, 11.7, 2.9, 1.9, .9, 'Flash\n0x0800 0000', ORANGE); block(ax, 9.4, .5, 1.5, .9, 'USART,\nUSB, …', GREEN); block(ax, 11.7, .5, 1.9, .9, 'системний\nзавантажувач', GREEN, 9.5)
arrow(ax, (2.8, 3.25), (4.6, 3.25), text='USB', style='<|-|>'); arrow(ax, (6.8, 3.35), (9.4, 3.35), BLUE, 'SWDIO  PA13', style='<|-|>'); ax.text(8.1, 3.2, 'SWCLK  PA14\nNRST, GND', ha='center', va='top', fontsize=9, color=BLUE)
arrow(ax, (10.9, 3.35), (11.7, 3.35), BLUE); ax.plot([1.5, 1.5, 9.1], [2.6, .95, .95], color=GREEN, lw=1.6); arrow(ax, (8.9, .95), (9.4, .95), GREEN); ax.text(5.4, 1.05, 'без програматора: UART або USB, вхід BOOT0 = 1', ha='center', va='bottom', fontsize=9.5, color=GREEN)
arrow(ax, (10.9, .95), (11.7, .95), GREEN); arrow(ax, (12.65, 1.4), (12.65, 2.9), GREEN); plt.show()
''')
n.md(r'''
**Спосіб 1: SWD і ST-Link.** Програматор двома сигнальними проводами отримує доступ до шини мікроконтролера: може зупинити ядро, прочитати й записати будь-яку адресу. OpenOCD завантажує в ОЗП маленьку програму запису, передає їй дані частинами, перевіряє результат і скидає МК. Одна команда:

```bash
openocd -f interface/stlink.cfg -f target/stm32g4x.cfg \
        -c "program build/Debug/STM32_C_Template.elf verify reset exit"
```

Саме її виконує скрипт `run_flash.sh` шаблону. Для файла `.bin` потрібно ще додати адресу `0x08000000`. Плата NUCLEO підтримує й зовсім простий спосіб: вона з'являється в комп'ютері як диск, на який можна скопіювати файл `.bin`.

**Спосіб 2: системний завантажувач.** У кристалі є окрема пам'ять з програмою виробника. Якщо запуститися з неї, вона чекає на прошивку через UART, USB або інші інтерфейси (перелік для кожного МК і номери виводів — у документі AN2606). Програматор тоді не потрібен.

Звідки запускатися, мікроконтролер вирішує після скидання:

| BOOT0 | біт nBOOT1 | Звідки запуск |
|---|---|---|
| 0 | будь-який | Flash: ваша програма |
| 1 | 1 (заводське значення) | системний завантажувач |
| 1 | 0 | SRAM1 |

Значення BOOT0 береться з виводу **PB8** або з біта `nBOOT0` в особливих комірках Flash (option bytes); джерело обирає біт `nSWBOOT0`.

**Спосіб 3: власний завантажувач.** Маленька програма на початку Flash приймає нову прошивку (наприклад, радіоканалом), перевіряє її контрольну суму й записує далі. Основна програма компонується з іншою адресою початку FLASH у скрипті, а завантажувач перед переходом переставляє таблицю векторів (`SCB->VTOR`).
''')
n.md(n.box('mistake', 'плата «не запускається», коли під\'єднано датчик I²C', r'''
У нашому курсі PB8 — це ще й лінія SCL інтерфейсу I²C1 (Лекція 11), а лінії I²C підтягнуто резисторами до живлення. Отже, під час скидання на PB8 високий рівень, BOOT0 = 1, і замість вашої програми запускається системний завантажувач. Без датчика все працює, з ним — «мовчить».

Рішення — один раз змінити option bytes у STM32CubeProgrammer: `nSWBOOT0 = 0` (не зважати на вивід) і `nBOOT0 = 1` (запуск із Flash). Після цього PB8 — звичайний вивід. Не чіпайте при цьому рівень захисту RDP: рівень 2 вимикає налагодження назавжди.
'''))
n.md(r'''
### ⚙️ Власна секція: блок налаштувань за сталою адресою <a class="anchor" id="demo-config"></a>

Серійний номер і калібрувальні коефіцієнти мають бути різними в кожному приладі, а прошивка — однаковою. Для цього останню сторінку Flash віддають під налаштування: програма завжди шукає їх за адресою `0x0801F800`, а на виробництві цю сторінку записують окремо.

У скрипті потрібні дві зміни: **зменшити** ділянку FLASH на одну сторінку, щоб код туди не потрапив, і додати нову ділянку із секцією. Заодно помістимо одну функцію в ОЗП: секцію `.RamFunc` скрипт уже має всередині `.data`, тож код скопіює той самий цикл із `Reset_Handler`.
''')
n.code(r'''
ld_cfg = LD.replace('FLASH (rx)      : ORIGIN = 0x8000000, LENGTH = 128K',
                    'FLASH (rx)      : ORIGIN = 0x8000000, LENGTH = 126K\nCONFIG (r)      : ORIGIN = 0x801F800, LENGTH = 2K')
ld_cfg = ld_cfg.replace('  /* used by the startup',
                        '  /* Налаштування приладу: остання сторінка Flash */\n  .config :\n  {\n    KEEP(*(.config))\n  } >CONFIG\n\n  /* used by the startup')
src['config'] = r"""
#include "stm32g4xx.h"

typedef struct { uint32_t magic, serial; float vref; } config_t;

__attribute__((section(".config"))) const volatile config_t config = {0xC0F16A11, 1, 3.300f};

volatile uint32_t serial, mv, ran_at;

__attribute__((section(".RamFunc"), noinline)) uint32_t to_mv(uint32_t code)   /* виконується з ОЗП */
{
    uint32_t pc;
    __asm volatile ("mov %0, pc" : "=r" (pc));                                 /* звідки нас виконують */
    ran_at = pc;
    return (uint32_t)(code * config.vref * 1000.0f / 4096.0f);
}

int main(void)
{
    if (config.magic == 0xC0F16A11) serial = config.serial;
    mv = to_mv(2048);
    while (1) { __WFI(); }
}
"""
g = build(src['config'], ld=ld_cfg); print(*[f'{nm:<9} 0x{a:08X}  {z} {noun(z, "байт")}' for nm, a, z, _ in g.sections if nm in ('.text', '.config', '.data')], sep='\n')
print(f'config за адресою 0x{g.symbols["config"][0]:08X}, to_mv() за адресою 0x{g.symbols["to_mv"][0] & ~1:08X}\n')
def show(m, name): print(f'{name}: серійний номер {m.var("serial"):>4}, код 2048 → {m.var("mv")} мВ, to_mv() виконувалася з адреси 0x{m.var("ran_at"):08X}')
show(Board(g).run(us=200), 'прилад 1')
# «виробництво»: ту саму прошивку записано в інший прилад, змінено лише сторінку налаштувань
g.segments = [(a, struct.pack('<IIf', 0xC0F16A11, 2025, 3.268)) if a == 0x0801F800 else (a, d) for a, d in g.segments]
show(Board(g).run(us=200), 'прилад 2'); print('перевірка: 2048·3300/4096 =', 2048*3300//4096, 'мВ;  2048·3268/4096 =', 2048*3268//4096, 'мВ')
print(f'\nBIN тепер {len(g.bin())} {noun(len(g.bin()), "байт")}, хоча коду й даних лише {g.size()["flash"]}; HEX — {len(g.hex())} {noun(len(g.hex()), "символ")}')
''', hidden=False)
n.md(r'''
Три деталі цього прикладу варті уваги:

- **`const volatile`.** Без `volatile` компілятор побачив би значення `1` і `3.3` у тексті програми, підставив їх у код і ніколи не прочитав би сторінку: прилад 2 вважав би себе приладом 1.
- **Файл BIN виріс до розміру майже всієї Flash.** Адрес у ньому немає, тому проміжок між кодом і сторінкою налаштувань довелося заповнити. У HEX і ELF проміжків немає. Уявіть, що секцію `.data` помилково залишили без `AT> FLASH`: файл BIN тягнувся б від `0x08000000` до `0x20000000` — сотні мегабайтів. Величезний BIN — вірна ознака помилки у скрипті.
- **Функція в ОЗП.** Так роблять, коли треба працювати під час стирання Flash (вона в цей час зайнята) або позбутися тактів очікування. Ціна — код займає і Flash, і ОЗП. Наш емулятор тактів очікування не моделює, тож виграш у швидкості вимірюйте на платі.
''')
n.questions('файли та запис', [
    ('Чому для налагодження потрібен саме ELF, хоча у МК записано ті самі байти, що у BIN?', 'Зневаджувачеві потрібні імена, типи та відповідність адрес рядкам тексту. Вони є лише в ELF, і зневаджувач читає їх з диска комп\'ютера.'),
    ('Розшифруйте рядок `:0400000508000000EF`.', '4 байти, тип 05 — адреса запуску `0x08000000`. Сума 04 + 00 + 00 + 05 + 08 + 00 + 00 + 00 = 11₁₆ = 17; 256 − 17 = 239 = EF₁₆: рядок цілий.'),
    ('Прилад у корпусі, контакти SWD недоступні, але виведено UART і BOOT0. Як оновити прошивку?', 'Подати на BOOT0 (PB8) одиницю, скинути МК і записати прошивку через системний завантажувач програмою STM32CubeProgrammer. Потім повернути BOOT0 = 0 і скинути ще раз.'),
    ('Програма зберігає лічильник у Flash кожну секунду. Що не так?', 'Щоб змінити значення, сторінку треба стерти, а кількість стирань обмежена: сторінка зношується. Крім того, доки Flash стирається, програма з неї не виконується. Потрібна зовнішня пам\'ять FRAM чи EEPROM або рідкісний запис по черзі в різні місця.')])

n.problems('компонування і запуск', [
    ('Прошивка має text = 41 200, data = 2 600, bss = 14 900 байтів. Скільки зайнято Flash (128 КБ) та ОЗП (32 КБ)? Скільки лишається на стек, якщо купу не використовують? Чи варто додати `const` до таблиці на 2 048 байтів, яка тепер у `.data`?',
     r'''Flash: $41\,200 + 2\,600 = 43\,800$ байтів ($43\,800/131\,072 \approx 33{,}4\,\%$). ОЗП: $2\,600 + 14\,900 = 17\,500$ байтів (53,4 %), на стек лишається $32\,768 - 17\,500 = 15\,268$ байтів. З `const` таблиця перейде в `.rodata`: Flash не зміниться (2 048 байтів перейдуть із data до text), а ОЗП зменшиться на 2 048 байтів. Варто.'''),
    ('Обчисліть контрольну суму рядка HEX з 4 байтами даних `DE AD BE EF` за адресою 0x0800F010. Який рядок типу 04 має стояти перед ним?',
     r'''Рядок: `:04F01000DEADBEEFCC`, де CC — невідома сума. Сума: 04 + F0 + 10 + 00 = 104₁₆ (260); DE + AD + BE + EF = 338₁₆ (824); разом $1084 = 43C_{16}$, молодший байт 3C₁₆ = 60, $256 - 60 = 196 = C4_{16}$. Повністю: `:04F01000DEADBEEFC4`. Перед ним — `:020000040800F2`, бо старша половина адреси 0x0800.'''),
    ('Код запуску обнуляє `.bss` розміром 20 КБ циклом, що витрачає 6 тактів на слово, від HSI 16 МГц. На скільки це відкладе `main()`? Чи пришвидшить запуск налаштування PLL на 170 МГц на початку `main()`?',
     r'''Слів: $20\,480/4 = 5\,120$; тактів $5\,120\cdot 6 = 30\,720$; час $30\,720/(16\cdot10^6) = 1{,}92$ мс. PLL у `main()` не допоможе, бо обнулення вже відбулося. Можна винести великий буфер в окрему секцію `NOLOAD`, яку не обнуляють, якщо програма однаково заповнює його перед читанням.'''),
    ('Функція `decode()` має локальний масив `uint8_t buf[1024]` і викликається з `main()`, а переривання UART викликає `snprintf()`, яка потребує близько 400 байтів стека. Оцініть потрібний стек і запропонуйте, як його зменшити.',
     r'''`main` (≈ 50) + `decode` (1024 + ≈ 40) + вхід у переривання (32, з FPU до 108) + обробник і `snprintf` (≈ 430) ≈ 1 650 байтів, із запасом близько 2,5 КБ. У скрипті CubeMX зарезервовано 0x400 = 1 КБ, цього замало. Зменшити: зробити `buf` статичним (тоді його видно у `size`), прибрати форматування з переривання — у ньому лише покласти байт у буфер, а текст готувати в `main()`.'''),
    ('До проєкту додали бібліотеку, і компонувальник пише `undefined reference to \'_sbrk\'`. Звідки взявся цей запит і що робити?',
     r'''Хтось у бібліотеці викликає `malloc()` (часто через `printf`), а newlib просить пам'ять у системної функції `_sbrk`, якої без операційної системи немає. Варіанти: додати файл `sysmem.c` з її реалізацією (у шаблоні він є) або, якщо купа не потрібна, з'ясувати у файлі `.map`, хто саме «покликав» `malloc`, і позбутися цього виклику.''')])

n.finish('що відбувається між main.o і main()', r'''
- Компонувальник **з'єднує імена з адресами**: на кожне потрібне ім'я — рівно одне визначення. Жодного — `undefined reference`, два — `multiple definition`. Слабке визначення поступається звичайному.
- Код і константи — у Flash (`.text`, `.rodata`), нульові змінні — в ОЗП (`.bss`), а змінні з початковими значеннями займають **обидві** пам'яті (`.data`: LMA у Flash, VMA в ОЗП). Незмінні таблиці позначайте `const`.
- Скрипт компонувальника описує пам'ять кристала, порядок секцій і символи `_sidata`, `_sdata`, `_edata`, `_sbss`, `_ebss`, `_estack`, якими користується код запуску.
- Після скидання ядро бере SP і PC з **таблиці векторів**; `Reset_Handler` копіює `.data`, обнуляє `.bss` і лише тоді викликає `main()`.
- Стек росте назустріч змінним, і **ніщо його не зупиняє**. Глибину оцінюють за `-fstack-usage` і вимірюють заповненням.
- ELF — для налагодження, HEX — байти з адресами й контрольними сумами, BIN — самі байти. Записують через SWD (ST-Link) або системний завантажувач (BOOT0 = 1).
''', ['GNU Binutils. The GNU linker (ld): Linker Scripts. — https://sourceware.org/binutils/docs/ld/',
      'STMicroelectronics. AN2606: STM32 microcontroller system memory boot mode. Application note.',
      'Intel Corporation. Hexadecimal Object File Format Specification. Revision A. — 1988.'])

def merge(cells):
    """З'єднати сусідні текстові комірки розділу; шапка, зміст, запитання, задачі й підсумок лишаються окремими."""
    out = cells[:4]
    for c in cells[4:]:
        alone = any(k in c.source[:60] for k in ('### ✅', '### 📝 Задачі', '## 📌', '## 📚', '<div align')) if c.cell_type == 'markdown' else True
        if not alone and out[-1].cell_type == 'markdown' and not out[-1].metadata.get('alone') and len(out) > 4: out[-1].source += '\n\n' + c.source
        else:
            out.append(c)
            if alone and c.cell_type == 'markdown': c.metadata['alone'] = True
    for c in out: c.metadata.pop('alone', None)
    return out
n.cells = merge(n.cells)
print(n.save())

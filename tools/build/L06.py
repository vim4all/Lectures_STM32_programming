from nbgen import *

n = NB('06')
n.header(['Будова проєкту STM32_C_Template: CubeMX, блоки USER CODE, скрипти, контейнер розробника',
          'Система збирання CMake і Ninja: конфігурації Debug та Release, інкрементне збирання',
          'Три способи звертатися до периферії: CMSIS, LL і HAL; ціна <code>printf</code>',
          'Налагодження через SWD: OpenOCD, GDB, точки зупину та спостереження, виведення через SWO',
          'HardFault: як за вмістом регістрів знайти рядок з помилкою',
          'Git для проєктів прошивок'])
n.toc([(0, 'Анатомія проєкту', 'project'),
       (1, '⚙️ Шаблон у роботі', 'demo-template'),
       (1, 'CubeMX і блоки USER CODE', 'cubemx'),
       (1, '🔬 Що переживе повторну генерацію', 'demo-regen'),
       (0, 'Система збирання: CMake і Ninja', 'cmake'),
       (1, '⚙️ Перше й повторне збирання', 'demo-ninja'),
       (1, '🔬 Що перезбереться', 'demo-touch'),
       (0, 'CMSIS, LL і HAL', 'layers'),
       (1, '⚙️ Одна задача трьома способами', 'demo-api'),
       (1, '⚙️ Скільки коштує printf', 'demo-printf'),
       (0, 'Налагодження: OpenOCD, GDB, SWO', 'debug'),
       (1, 'Команди GDB', 'gdb'),
       (1, '⚙️ Хто псує змінну: точка спостереження', 'demo-watch'),
       (1, '⚙️ Виведення через SWO', 'swo'),
       (0, 'HardFault: від регістрів до рядка програми', 'hardfault'),
       (1, '⚙️ Розслідування', 'demo-fault'),
       (1, '🔬 Різні помилки — різні ознаки', 'demo-faults'),
       (0, 'Git для прошивок', 'git'),
       (0, '📌 Підсумок лекції', 'summary'),
       (0, '📚 Рекомендована література', 'references')])
n.setup(r'''
# ---------- допоміжні функції цієї лекції ----------
import tempfile, re, shutil, time, subprocess
from stm32.sim import A
from unicorn import UC_HOOK_MEM_WRITE
BLUE, RED, GREEN, ORANGE, VIOLET, GRAY = '#4f46e5', '#dc2626', '#0d9488', '#ea580c', '#7c3aed', '#64748b'

def block(ax, x, y, w, h, text, color=BLUE, fs=10, fill=.13, **kw):
    ax.add_patch(patches.Rectangle((x, y), w, h, fc=color, ec='none', alpha=fill)); ax.add_patch(patches.Rectangle((x, y), w, h, fc='none', ec=color, lw=1.4))
    ax.text(x + w/2, y + h/2, text, ha='center', va='center', fontsize=fs, **kw)

def arrow(ax, p, q, color='#334155', text='', dy=.12, fs=9, style='-|>', **kw):
    ax.annotate('', q, p, arrowprops=dict(arrowstyle=style, color=color, lw=1.6, **kw))
    if text: ax.text((p[0] + q[0])/2, (p[1] + q[1])/2 + dy, text, ha='center', va='bottom', fontsize=fs, color=color)

def canvas(w, h, figsize):
    fig, ax = plt.subplots(figsize=figsize); ax.set_xlim(0, w); ax.set_ylim(0, h); ax.axis('off'); ax.grid(False); return ax

def addr2line(f, addr):
    """Функція і рядок програми за адресою машинного коду (arm-none-eabi-addr2line)."""
    fn, loc = sh(['arm-none-eabi-addr2line', '-f', '-e', f.elf, hex(addr & ~1)]).split('\n')[:2]; return fn, loc.split('/')[-1].split(' ')[0]

def line_of(name, loc):
    """Текст рядка програми src[name] за записом 'main.c:12'."""
    k = re.search(r':(\d+)', loc); return src[name].lstrip('\n').splitlines()[int(k.group(1)) - 1].strip() if k else '?'
''')

# ================================================================= 1
n.md(r'''
---

# Анатомія проєкту <a class="anchor" id="project"></a>

''' + n.goals(['Знаходити в проєкті STM32 свій код, згенерований код, бібліотеки та налаштування збирання',
               'Користуватися CubeMX так, щоб повторна генерація не знищила вашої роботи',
               'Збирати, записувати й запускати шаблон у Linux та у Windows']) + n.concepts([
    ('STM32CubeMX', 'Програма ST, у якій обирають виводи, тактування й периферію, а вона генерує код ініціалізації'),
    ('Файл <code>.ioc</code>', 'Проєкт CubeMX: текстовий список усіх налаштувань'),
    ('<code>USER CODE BEGIN/END</code>', 'Позначки, між якими CubeMX не змінює текст під час повторної генерації'),
    ('HAL', 'Hardware Abstraction Layer: бібліотека ST з однаковими функціями для всіх STM32'),
    ('Контейнер розробника (dev container)', 'Готове середовище Linux з усіма інструментами, яке VS Code запускає через Docker')]))
n.md(r'''
У Лекціях 4 і 5 ми збирали прошивки з одного-двох файлів і бачили кожен етап. Справжній проєкт має сотні файлів, але етапи ті самі. Залишилося розібратися, *хто* пише кожен файл і *хто* запускає компілятор. Розберімо це на шаблоні [STM32_C_Template](https://github.com/vim4all/STM32_C_Template), копія якого лежить у теці `firmware/` нашого курсу. На ньому побудовано всі лабораторні роботи.

| Файл або тека | Хто створює | Чи змінювати | Що там |
|---|---|---|---|
| `STM32_C_Template.ioc` | ви в CubeMX | так, у CubeMX | виводи, тактування, периферія |
| `Core/Src/main.c` | CubeMX | **лише між `USER CODE`** | ініціалізація та `main()` |
| `Core/Src/stm32g4xx_it.c` | CubeMX | лише між `USER CODE` | обробники переривань |
| `Core/Src/stmGPIO.c`, `.h` | ви | так | код вашого застосунку |
| `Drivers/` | CubeMX | ні | HAL, LL і CMSIS |
| `startup_stm32g431xx.s`, `STM32G431XX_FLASH.ld` | CubeMX | рідко | запуск і розміщення в пам'яті (Лекція 5) |
| `cmake/` | CubeMX | ні | прапорці компілятора, список згенерованих файлів |
| `CMakeLists.txt`, `CMakePresets.json` | шаблон | так | ваші файли та прапорці, варіанти збирання |
| `run_*.sh` | шаблон | за потреби | по одному скрипту на кожну дію |
| `.devcontainer/`, `.vscode/` | шаблон | за потреби | контейнер, кнопки збирання й налагодження |
| `build/` | CMake | ні, можна стерти | результати збирання |

Головна думка цієї таблиці: **ваш код і чужий код лежать окремо**. Файли, які щось генерує, не редагують, бо зміни зникнуть. Свої функції пишуть у власних файлах і лише викликають із `main.c`.

Щоденна робота вкладається у чотири команди:

```bash
./run_build.sh            # зібрати Debug (або: ./run_build.sh Release)
./run_flash.sh            # записати в плату через ST-Link
./run_terminal.sh         # відкрити термінал: printf через USART2, 115200
./run_rebuild.sh          # зібрати й одразу записати
```

**У Linux** інструменти встановлює скрипт `install_toolchain.sh`. **У Windows** (і в Linux, якщо не хочеться нічого встановлювати) відкрийте теку у VS Code й оберіть *Reopen in Container*: Docker створить контейнер, у якому вже є компілятор, CMake, OpenOCD і GDB тих самих версій. Так у всіх студентів групи однаковий компілятор, і прошивка збирається однаково. Щоб контейнер у Windows побачив ST-Link, USB-пристрій передають йому програмою `usbipd`; для цього є скрипт `tools/attach_stlink.ps1`.

### ⚙️ Шаблон у роботі <a class="anchor" id="demo-template"></a>

Зберімо файли шаблону без змін, лише скоротивши паузу з 500 до 5 мс, щоб не моделювати секунди, і запустімо в емуляторі.
''')
n.code(r'''
tpl = {f_: open(f'{FW}/Core/Src/{f_}', encoding='utf-8').read() for f_ in ('main.c', 'stm32g4xx_it.c', 'stm32g4xx_hal_msp.c', 'stmGPIO.c')}
fast = dict(tpl); fast['main.c'] = tpl['main.c'].replace(', 500)', ', 5)')
mcu = Board(build(fast, hal=True)).run(ms=60)
print('термінал:\n' + mcu.uart_text().strip() + '\n')
scope(mcu, ['PA5', 'PB0', 'PA2'], names={'PA5': 'LED1 (PA5)', 'PB0': 'LED2 (PB0)', 'PA2': 'USART2 TX'}, title='STM32_C_Template: повідомлення в термінал, потім два світлодіоди по черзі'); plt.show()
r_ = mcu.edges('PA5')[0]; print(f'імпульс LED1: {(next(t for t in mcu.edges("PA5", False) if t > r_) - r_)*1e3:.2f} мс; частота ядра {mcu.clk["hclk"]/1e6:.0f} МГц; зауваження: {mcu.warnings or "немає"}')
''', hidden=False)
n.md(r'''
Імпульс довший за 5 мс, які передано в `HAL_Delay()`. Це не похибка моделі: функція не знає, яка частина поточної мілісекунди вже минула, тому чекає на один тік більше, щоб пауза була **не коротшою** за задану. Справжня тривалість лежить між 5 і 6 мс.

### CubeMX і блоки USER CODE <a class="anchor" id="cubemx"></a>

Ви обираєте на рисунку кристала вивід PA5, вказуєте *GPIO_Output* і мітку `LED1`, а CubeMX записує це у файл `.ioc` та створює код. Файл `.ioc` — звичайний текст:
''')
n.code(r'''
ioc = open(f'{FW}/STM32_C_Template.ioc', encoding='utf-8').read().splitlines()
print('у .ioc:'); print(*['   ' + l for l in ioc if l.startswith(('PA5', 'RCC.PLLN', 'RCC.SYSCLKFreq_VALUE', 'Mcu.UserName'))], sep='\n')
m_ = tpl['main.c'].splitlines(); print('\nу Core/Inc/main.h:'); print(*['   ' + l for l in open(f'{FW}/Core/Inc/main.h').read().splitlines() if 'LED1' in l], sep='\n')
i = next(k for k, l in enumerate(m_) if 'GPIO pin : LED1_Pin' in l); print('\nу Core/Src/main.c:'); print('\n'.join(m_[i:i + 6]))
tags = re.findall(r'USER CODE BEGIN (.+?) \*', tpl['main.c']); print(f'\nблоків USER CODE у main.c: {len(tags)}:', ', '.join(tags))
''')
n.md(r'''
Коли згодом знадобиться, наприклад, АЦП, ви знову відкриєте `.ioc`, додасте його та натиснете *Generate Code*. CubeMX **напише `main.c` заново**, але спершу прочитає з нього вміст між кожною парою `/* USER CODE BEGIN X */` і `/* USER CODE END X */` та вставить його в новий файл на ті самі місця. Усе, що стоїть поза ними, зникає без попередження.

### 🔬 Що переживе повторну генерацію <a class="anchor" id="demo-regen"></a>

Наступна функція повторює цей принцип на справжньому `main.c` шаблону: бере «свіжий» файл і переносить у нього блоки зі зміненого. (Це наша спрощена модель, а не сам CubeMX.) Оберіть, куди вставити свій рядок.
''')
n.code(r'''
def regenerate(old, fresh):
    """Свіжозгенерований файл + вміст блоків USER CODE зі старого."""
    keep = dict(re.findall(r'/\* USER CODE BEGIN (.+?) \*/(.*?)/\* USER CODE END \1 \*/', old, re.S))
    return re.sub(r'(/\* USER CODE BEGIN (.+?) \*/)(.*?)(/\* USER CODE END \2 \*/)', lambda k: k.group(1) + keep.get(k.group(2), k.group(3)) + k.group(4), fresh, flags=re.S)
PLACES = {'після MX_USART2_UART_Init(): USER CODE 2': '  /* USER CODE BEGIN 2 */\n', 'на початку main(): USER CODE 1': '  /* USER CODE BEGIN 1 */\n', 'усередині MX_GPIO_Init(), між згенерованими рядками': '  __HAL_RCC_GPIOB_CLK_ENABLE();\n',
          'у циклі while (1): USER CODE WHILE': '    my_led_blink(2, 1, 500);\n', 'одразу після SystemClock_Config();': '  SystemClock_Config();\n'}
def regen_demo(where=list(PLACES)[0]):
    mine = '    my_filter_init();      /* мій рядок */\n'; k = tpl['main.c'].index(PLACES[where]) + len(PLACES[where]); old = tpl['main.c'][:k] + mine + tpl['main.c'][k:]
    new = regenerate(old, tpl['main.c'])
    for name, t in (('до генерації', old), ('після генерації', new)):
        L_ = t.splitlines(); j = next((q for q, l in enumerate(L_) if 'my_filter_init' in l), None); base = j if j is not None else next(q for q, l in enumerate(L_) if PLACES[where].strip() in l) + 1
        print(f'── {name} ' + '─'*50); print('\n'.join(('▶ ' if 'my_filter' in l else '  ') + l for l in L_[max(base - 3, 0):base + 4]))
    print('\nрядок', 'ЗБЕРЕЖЕНО' if 'my_filter_init' in new else 'ВТРАЧЕНО')
interact(regen_demo, where=widgets.Dropdown(options=list(PLACES), description='місце', layout=widgets.Layout(width='520px')));
''')
n.md(n.box('mistake', 'правки в згенерованому коді', r'''
Найчастіша втрата роботи в проєктах STM32: змінити швидкість UART прямо в `MX_USART2_UART_Init()`, а через тиждень додати в CubeMX таймер. Швидкість тихо повернеться до старої. Три правила:

1. Параметри периферії змінюйте **в CubeMX**, а не в коді.
2. У блоках `USER CODE` лишайте короткі виклики, а сам код тримайте у своїх файлах.
3. Перед кожною генерацією робіть коміт у git, а після неї переглядайте `git diff`: видно кожен змінений рядок.
'''))
n.questions('будова проєкту', [
    ('Де змінити частоту ядра зі 170 на 80 МГц?', 'У файлі `.ioc` через CubeMX, а потім згенерувати код. Якщо змінити `SystemClock_Config()` вручну, наступна генерація поверне 170 МГц.'),
    ('Навіщо окремий файл `stmGPIO.c`, якщо функції можна написати в `main.c`?', 'CubeMX його не чіпає, його легко перенести в інший проєкт і перевірити окремо, а `main.c` лишається коротким.'),
    ('Чи можна стерти теку `build/`?', 'Так: у ній лише результати збирання. Її не зберігають у git і створюють знову командою збирання.'),
    ('Навіщо контейнер, якщо компілятор можна просто встановити?', 'Він фіксує версії всіх інструментів. Прошивка, зібрана через рік або на іншому комп\'ютері, буде такою самою.')])

# ================================================================= 2
n.md(r'''
---

# Система збирання: CMake і Ninja <a class="anchor" id="cmake"></a>

''' + n.goals(['Пояснювати, хто перетворює список файлів на команди компілятора',
               'Додавати до проєкту власний файл, шлях до заголовків і макрос',
               'Пояснювати, які файли перезбираються після зміни і чому']) + n.concepts([
    ('CMake', 'Програма, яка читає опис проєкту (<code>CMakeLists.txt</code>) і створює план збирання'),
    ('Ninja', 'Програма, яка виконує план: запускає компілятор паралельно й лише для змінених файлів'),
    ('Файл інструментів (toolchain file)', 'Опис крос-компілятора та його прапорців: <code>cmake/gcc-arm-none-eabi.cmake</code>'),
    ('Пресет (preset)', 'Іменований набір налаштувань: Debug або Release'),
    ('Граф залежностей', 'Схема «який файл із яких створено»; за нею визначають, що застаріло'),
    ('Інкрементне збирання', 'Повторення лише тих кроків, входи яких змінилися')]))
n.md(r'''
Команду компілятора з Лекції 4 довелося б набирати для кожного файла після кожної зміни. Доручімо це програмам. Їх дві, бо задачі різні: **CMake** знає *що* збирати, **Ninja** — *коли*.
''')
n.code(r'''
ax = canvas(14.4, 4.3, (12.8, 3.9))
block(ax, .1, 2.9, 2.9, .9, 'CMakeLists.txt\nфайли, шляхи, макроси', GRAY, 9.5); block(ax, .1, 1.7, 2.9, .9, 'CMakePresets.json\nDebug / Release', GRAY, 9.5); block(ax, .1, .5, 2.9, .9, 'gcc-arm-none-eabi.cmake\nкомпілятор, прапорці', GRAY, 9.5)
block(ax, 4.2, 1.5, 1.8, 1.3, 'CMake', BLUE, 13)
for y in (3.35, 2.15, .95): arrow(ax, (3.0, y), (4.2, 2.15))
arrow(ax, (6.0, 2.15), (7.0, 2.15)); block(ax, 7.0, 1.6, 1.8, 1.1, 'build.ninja\n(план)', GRAY); arrow(ax, (8.8, 2.15), (9.7, 2.15)); block(ax, 9.7, 1.5, 1.6, 1.3, 'Ninja', GREEN, 13)
for y, t in ((3.35, 'gcc -c main.c'), (2.55, 'gcc -c stmGPIO.c'), (1.75, 'gcc -c … (HAL)'), (.95, 'ld → .elf → .bin')): block(ax, 12.0, y - .3, 2.3, .6, t, VIOLET if y > 1 else ORANGE, 9.5); arrow(ax, (11.3, 2.15), (12.0, y))
ax.text(5.1, .75, 'рідко: коли змінився\nсклад проєкту', ha='center', fontsize=9.5, color=GRAY); ax.text(10.5, .75, 'щоразу', ha='center', fontsize=9.5, color=GRAY); plt.show()
''')
n.md(r'''
Щоб додати до проєкту свій файл `Core/Src/filter.c`, треба змінити два місця в кореневому `CMakeLists.txt`:

```cmake
target_sources(${CMAKE_PROJECT_NAME} PRIVATE
    Core/Src/stmGPIO.c
    Core/Src/filter.c            # ← новий файл
)

set_source_files_properties(
    Core/Src/stmGPIO.c
    Core/Src/filter.c            # ← і суворі попередження для нього
    PROPERTIES COMPILE_OPTIONS "-Wall;-Wextra;-Wshadow;-Wdouble-promotion"
)
```

Шляхи до заголовків додають у `target_include_directories`, макроси `-D` — у `target_compile_definitions`. Файл `cmake/stm32cubemx/CMakeLists.txt` не чіпають: його створює CubeMX.

**Пресети** описують два варіанти прошивки. Їхні прапорці задано у файлі інструментів: Debug — `-O0 -g3`, Release — `-Os -g0`. Кожен варіант має свою теку: `build/Debug` і `build/Release`, тож вони не заважають один одному.

### ⚙️ Перше й повторне збирання <a class="anchor" id="demo-ninja"></a>

Скопіюймо проєкт у тимчасову теку й зберімо справжніми командами `cmake --preset Debug` та `cmake --build --preset Debug`. Потім «змінюватимемо» різні файли й дивитимемося, скільки кроків виконає Ninja.
''')
n.code(r'''
HAVE_NINJA = bool(shutil.which('cmake') and shutil.which('ninja')); PRJ = tempfile.mkdtemp(prefix='prj_')
def run_cmd(*cmd): return subprocess.run(cmd, cwd=PRJ, capture_output=True, text=True, errors='replace').stdout
def ninja_plan():
    """Що виконає Ninja зараз (пробний запуск -n нічого не змінює)."""
    return [re.sub(r'.*/', '', l.split()[-1]).replace('.obj', '') for l in run_cmd('ninja', '-C', 'build/Debug', '-n').splitlines() if l.startswith('[')]
def touch(path): time.sleep(.02); os.utime(f'{PRJ}/{path}')
if HAVE_NINJA:
    for f_ in ('CMakeLists.txt', 'CMakePresets.json', 'startup_stm32g431xx.s', 'STM32G431XX_FLASH.ld'): shutil.copy(f'{FW}/{f_}', PRJ)
    for d_ in ('cmake', 'Core', 'Drivers'): shutil.copytree(f'{FW}/{d_}', f'{PRJ}/{d_}')
    t0 = time.time(); run_cmd('cmake', '--preset', 'Debug'); t1 = time.time(); out = run_cmd('cmake', '--build', '--preset', 'Debug'); t2 = time.time()
    print('\n'.join(l.replace(PRJ + '/', '') for l in out.splitlines()[-6:])); steps = {'усе з нуля': (out.count('Building'), 1, t2 - t1)}
    for name, path in (('нічого не змінено', None), ('stmGPIO.c', 'Core/Src/stmGPIO.c'), ('stmGPIO.h', 'Core/Inc/stmGPIO.h'), ('stm32g4xx_hal_conf.h', 'Core/Inc/stm32g4xx_hal_conf.h')):
        if path: touch(path)
        plan = ninja_plan(); t_ = time.time(); run_cmd('cmake', '--build', '--preset', 'Debug'); steps[name] = (sum(not x.endswith('.elf') for x in plan), sum(x.endswith('.elf') for x in plan), time.time() - t_)
    print(f'\nналаштування CMake: {t1 - t0:.1f} с\n' + f'{"змінено":<24}{"компіляцій":>11}{"компонувань":>13}{"час, с":>9}'); [print(f'{k:<24}{a:>11}{b:>13}{c:>9.2f}') for k, (a, b, c) in steps.items()]
    fig, ax = plt.subplots(figsize=(9, 2.9)); ax.barh(list(steps)[::-1], [v[0] for v in steps.values()][::-1], color=BLUE); ax.set_xlabel('Скільки файлів перекомпільовано'); ax.set_title('Інкрементне збирання'); ax.grid(axis='y', visible=False); plt.show()
else: print('Тут не встановлено cmake або ninja: sudo apt install cmake ninja-build')
''')
n.md(r'''
Звідки Ninja знає, що після зміни `stmGPIO.h` треба перекомпілювати саме ці файли? Під час компіляції GCC (прапорець `-MD`) записує список **усіх** заголовків, які прочитав препроцесор. Так виникає граф залежностей. Правило просте: якщо хоч один вхід новіший за результат, крок повторюють, а за ним — усе, що від нього залежить.

Звідси практичний висновок: заголовок, який під'єднують майже всі файли, дорогий. Зміна `stm32g4xx_hal_conf.h` перекомпілювала 20 файлів із 23. Порівнюйте кількість компіляцій, а не секунди: час залежить і від того, чим ще зайнятий комп'ютер, тому тут 20 файлів збиралися навіть довше, ніж увесь проєкт.

### 🔬 Що перезбереться <a class="anchor" id="demo-touch"></a>
''')
n.code(r'''
FILES = ['Core/Src/stmGPIO.c', 'Core/Src/main.c', 'Core/Inc/stmGPIO.h', 'Core/Inc/main.h', 'Drivers/STM32G4xx_HAL_Driver/Inc/stm32g4xx_hal_uart.h', 'startup_stm32g431xx.s']
def touch_demo(path=FILES[2]):
    if not HAVE_NINJA: print('потрібні cmake і ninja'); return
    run_cmd('ninja', '-C', 'build/Debug'); touch(path); p_ = ninja_plan()
    print(f'змінено {path} → кроків: {len(p_)}'); print('  перекомпілювати:', ', '.join(x for x in p_ if not x.endswith('.elf')) or '—'); print('  скомпонувати:   ', ', '.join(x for x in p_ if x.endswith('.elf')) or '—')
interact(touch_demo, path=widgets.Dropdown(options=FILES, value=FILES[2], description='змінити', layout=widgets.Layout(width='520px')));
''')
n.md(n.box('mistake', 'файл є, а функції «не існує»', r'''
Створили `filter.c`, під'єднали `filter.h`, а компонувальник пише `undefined reference to 'iir_step'`. CMake не шукає файли сам: збирається лише те, що перелічено в `target_sources`. Додайте файл до списку. Перезапускати CMake вручну не треба: Ninja помітить, що `CMakeLists.txt` змінився, і зробить це сама.

Друга подібна пастка — зміна скрипту компонувальника `.ld`. Для цього проєкту він не записаний у граф залежностей, тож після його редагування Ninja може відповісти *no work to do*. Зберіть начисто: `cmake --build --preset Debug --clean-first`.
'''))
n.questions('збирання', [
    ('Чим відрізняються завдання CMake та Ninja?', 'CMake з опису проєкту створює план (`build.ninja`) і запускається, коли змінюється склад або налаштування проєкту. Ninja виконує план і щоразу вирішує, які кроки потрібні.'),
    ('Чому Debug і Release лежать у різних теках?', 'Об\'єктні файли зібрано з різними прапорцями. У спільній теці перемикання варіанта щоразу перезбирало б усе.'),
    ('Ви змінили коментар у `main.h`. Чи буде перекомпіляція?', 'Так. Ninja порівнює час зміни файла, а не його зміст. Перекомпілюються всі файли, які під\'єднують `main.h`.'),
    ('Чому суворі попередження увімкнено лише для ваших файлів?', 'Код HAL написали не ви, виправляти його не варто. Його попередження сховали б ваші.')])

# ================================================================= 3
n.md(r'''
---

# CMSIS, LL і HAL <a class="anchor" id="layers"></a>

''' + n.goals(['Розрізняти рівні доступу до периферії та обирати рівень для конкретної задачі',
               'Вимірювати, скільки тактів і пам\'яті коштує зручність',
               'Оцінювати час, на який <code>printf</code> зупиняє програму']) + n.concepts([
    ('CMSIS', 'Стандарт Arm: заголовки з регістрами й функціями ядра; найнижчий рівень у мові C'),
    ('LL (Low-Layer)', 'Тонкі <code>static inline</code> функції ST: одна функція — одна дія з регістром'),
    ('HAL', 'Функції ST, що виконують цілу операцію: перевіряють параметри, чекають прапорців, ведуть стан'),
    ('Дескриптор (handle)', 'Структура HAL на зразок <code>UART_HandleTypeDef</code>: налаштування і поточний стан модуля'),
    ('Блокувальний виклик', 'Функція, яка повертається аж після завершення операції')]))
n.code(r'''
ax = canvas(12, 4.6, (11, 4.1))
block(ax, .3, 3.7, 9.4, .7, 'Ваш застосунок: main.c, filter.c, …', GRAY, 11); block(ax, .3, .2, 9.4, .7, 'Регістри периферії (адреси 0x4000 0000 …)', RED, 11)
block(ax, .3, 1.3, 2.7, 1.9, 'CMSIS\n\nGPIOA->BSRR = …', BLUE); block(ax, 3.65, 1.3, 2.7, 1.9, 'LL\n\nLL_GPIO_SetOutputPin(…)', GREEN, 9.5); block(ax, 7.0, 1.3, 2.7, 1.9, 'HAL\n\nHAL_GPIO_WritePin(…)', VIOLET, 9.5)
for x in (1.65, 5.0, 8.35): arrow(ax, (x, 3.7), (x, 3.2)); arrow(ax, (x, 1.3), (x, .9))
ax.annotate('', (11.2, .3), (11.2, 4.3), arrowprops=dict(arrowstyle='<|-|>', color=GRAY, lw=1.5)); ax.text(11.0, 4.0, 'зручність', ha='right', va='center', fontsize=9.5, color=GRAY); ax.text(11.0, .55, 'контроль', ha='right', va='center', fontsize=9.5, color=GRAY); plt.show()
''')
n.md(r'''
Усі три способи закінчуються тим самим записом у регістр. Різниця в тому, скільки роботи виконується навколо цього запису і хто відповідає за помилки.

| | CMSIS (регістри) | LL | HAL |
|---|---|---|---|
| Що треба знати | кожен біт з RM0440 | який регістр за що відповідає | назву операції |
| Перенесення на інший STM32 | переписати | частково | майже без змін |
| Обробка помилок, тайм-аути | самостійно | самостійно | є |
| Переривання та DMA | самостійно | самостійно | готові функції та зворотні виклики |
| Обсяг і час | мінімальні | майже такі самі | більші |

### ⚙️ Одна задача трьома способами <a class="anchor" id="demo-api"></a>

Задача: налаштувати PA5 як вихід і перемикати його. Одна програма, рівень обирає макрос `API`.
''')
n.c('api', r'''
#if API == 1
#include "stm32g4xx.h"                               /* CMSIS */
#elif API == 2
#include "stm32g4xx_ll_bus.h"                        /* LL */
#include "stm32g4xx_ll_gpio.h"
#else
#include "stm32g4xx_hal.h"                           /* HAL */
#endif

volatile uint32_t c_init, c_toggle, c_empty;

static void led_init(void)
{
#if API == 1
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    (void)RCC->AHB2ENR;
    GPIOA->MODER = (GPIOA->MODER & ~GPIO_MODER_MODE5) | GPIO_MODER_MODE5_0;
#elif API == 2
    LL_AHB2_GRP1_EnableClock(LL_AHB2_GRP1_PERIPH_GPIOA);
    LL_GPIO_SetPinMode(GPIOA, LL_GPIO_PIN_5, LL_GPIO_MODE_OUTPUT);
#else
    GPIO_InitTypeDef gpio = {.Pin = GPIO_PIN_5, .Mode = GPIO_MODE_OUTPUT_PP};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    HAL_GPIO_Init(GPIOA, &gpio);
#endif
}

static inline void led_toggle(void)
{
#if API == 1
    uint32_t odr = GPIOA->ODR;
    GPIOA->BSRR = ((odr & GPIO_ODR_OD5) << 16) | (~odr & GPIO_ODR_OD5);
#elif API == 2
    LL_GPIO_TogglePin(GPIOA, LL_GPIO_PIN_5);
#else
    HAL_GPIO_TogglePin(GPIOA, GPIO_PIN_5);
#endif
}

int main(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    uint32_t t = DWT->CYCCNT;
    c_empty = DWT->CYCCNT - t;                       /* ціна самого вимірювання */
    t = DWT->CYCCNT; led_init();   c_init = DWT->CYCCNT - t;
    t = DWT->CYCCNT; led_toggle(); c_toggle = DWT->CYCCNT - t;
    while (1) { led_toggle(); }                      /* найбільша частота перемикання */
}
''', '-Os -DAPI=1')
n.code(r'''
API = ['CMSIS', 'LL', 'HAL']; res = []
for k, nm in enumerate(API, 1):
    f = build(src['api'], hal=(k == 3), defs=[f'API={k}'], opt='-O2'); b = Board(f).run(us=200); e = b.var('c_empty')
    res.append((f.size()['flash'], b.var('c_init') - e, b.var('c_toggle') - e, b.freq('PA5', 1e-4)))
print(f'{"":<8}{"Flash, байти":>13}{"налаштування, тактів":>23}{"перемикання, тактів":>22}{"меандр у циклі, кГц":>21}')
for nm, r in zip(API, res): print(f'{nm:<8}{r[0]:>13}{r[1]:>23}{r[2]:>22}{r[3]/1e3:>21.0f}')
fig, ax = plt.subplots(1, 3, figsize=(12, 3.2))
for a, k, t in zip(ax, (0, 1, 2), ('Flash, байти', 'Налаштування, тактів', 'Перемикання, тактів')):
    v = [r[k] for r in res]; bars = a.bar(API, v, color=[BLUE, GREEN, VIOLET]); a.set_title(t, fontsize=11); a.grid(axis='x', visible=False); a.set_ylim(0, max(v)*1.18); a.bar_label(bars, fontsize=10)
plt.tight_layout(); plt.show()
''')
n.md(r'''
- **Перемикання через LL таке саме швидке, як через регістри.** Функції LL — `static inline`, і після оптимізації від них лишаються ті самі інструкції (Лекція 4). Налаштування трохи довше, бо універсальна функція обчислює маски для довільного виводу.
- **HAL платить за універсальність.** `HAL_GPIO_Init()` у циклі перебирає всі виводи з маски й перевіряє всі режими, хоча нам потрібен один.
- **Чи це важливо?** Залежить від того, як часто виконується дія.

**Приклад.** Світлодіод перемикається щомілісекунди при 170 МГц. На мілісекунду припадає 170 000 тактів. Навіть якщо HAL витратить на перемикання 20 тактів замість 5, це $20/170\,000 \approx 0{,}012\,\%$ часу: різниці ніхто не помітить. А тепер програмний SPI з частотою 5 МГц: на пів періоду є $170/10 = 17$ тактів. Два-три виклики HAL разом із логікою циклу сюди вже не вміщуються, а записи в `BSRR` — так.

Звідси звичайна стратегія, якої дотримуємося в курсі: **ініціалізація — HAL** (виконується раз, важливі правильність і читабельність), **критичні за часом місця — регістри або LL**. Обидва підходи можна змішувати в одному проєкті. Але не керуйте тим самим модулем двома способами навперемін: HAL зберігає стан у дескрипторі й не дізнається про ваші зміни.

### ⚙️ Скільки коштує printf <a class="anchor" id="demo-printf"></a>

`printf` — найзручніший засіб подивитися, що діється в програмі. Його ціна складається з двох частин: коду форматування у Flash і часу. Функція `HAL_UART_Transmit()` блокувальна: процесор стоїть, доки не піде останній байт. Кадр UART має 10 бітів (старт, 8 даних, стоп), отже,

$$t = \frac{10\,n}{\text{baud}},$$

де $n$ — кількість символів. На швидкості 115200 це 86,8 мкс на символ, або близько 14 800 тактів ядра.
''')
n.c('cost', r'''
#include "course.h"
#include <stdio.h>

volatile uint32_t cyc;

int main(void)
{
    HAL_Init();
    clock_170mhz();
    console_init(115200);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

    uint32_t t = DWT->CYCCNT;
#if HOW == 1
    HAL_UART_Transmit(&huart2, (const uint8_t *)"U = 1234 mV\r\n", 13, 100);   /* готовий текст */
#elif HOW == 2
    printf("U = %d mV\r\n", 1234);
#elif HOW == 3
    printf("U = %.3f V\r\n", 1.234);
#endif
    cyc = DWT->CYCCNT - t;
    while (1) { __WFI(); }
}
''', 'hal -DHOW=2')
n.code(r'''
rows = []
for nm, how, link in (('без виведення', 0, ''), ('готовий рядок', 1, ''), ('printf %d', 2, ''), ('printf %f (без прапорця)', 3, ''), ('printf %f, -u _printf_float', 3, '-u _printf_float')):
    f = build(src['cost'], hal=True, defs=[f'HOW={how}'], link=link); b = Board(f).run(ms=4); txt = b.uart_text().strip(); k = len(b.uart_bytes()); rows.append((nm, f.size()['flash'], b.var('cyc'), txt))
    want = 10*k/115200*1e6; print(f'{nm:<29}Flash {rows[-1][1]:>6} {noun(rows[-1][1], "байт")}; {rows[-1][2]/170:>7.0f} мкс' + (f' (за формулою {want:.0f} мкс, {k} {noun(k, "символ")}); у терміналі: {txt!r}' if k else ''))
fig, ax = plt.subplots(figsize=(9, 2.8)); v = [r[1]/1024 for r in rows]; bars = ax.barh([r[0] for r in rows][::-1], v[::-1], color=[RED, ORANGE, ORANGE, GREEN, GRAY]); ax.bar_label(bars, fmt='%.1f КБ', padding=4, fontsize=10); ax.set_xlim(0, max(v)*1.15); ax.set_xlabel('Flash, КБ'); ax.grid(axis='y', visible=False); plt.show()
''')
n.md(r'''
Що звідси випливає:

- Форматування цілих чисел забирає кілька кілобайтів Flash, підтримка `%f` — ще більше. Без прапорця `-u _printf_float` замість числа виводиться порожнє місце, і це не помилка програми. У проєкті CMake прапорець додають так: `target_link_options(${CMAKE_PROJECT_NAME} PRIVATE -u _printf_float)`.
- Дешевша заміна — виводити цілі: `printf("U = %d.%03d V", mv / 1000, mv % 1000)` для невід'ємних значень.
- Час визначає **UART**, а не форматування. Один рядок тексту зупиняє програму приблизно на мілісекунду. Якщо поставити такий `printf` у переривання таймера з частотою 10 кГц, воно ніколи не встигне завершитися вчасно. Рішення — кільцевий буфер і переривання або DMA (Лекції 10 і 12) чи SWO, про який ітиметься далі.
''')
n.md(n.box('mistake', 'printf змінює те, що вимірює', r'''
Програма має рідкісний збій. Ви додаєте `printf`, і збій зникає. Помилку не виправлено: затримка в мілісекунду змінила порядок подій. Так поводяться гонки між `main()` і перериваннями та пропущені тайм-аути. Для таких помилок потрібні засоби, що майже не впливають на час: запис у кільцевий буфер в ОЗП, імпульс на вільному виводі й осцилограф, SWO або точка спостереження.
'''))
n.questions('рівні доступу', [
    ('Чому перемикання через LL таке саме швидке, як через регістри?', 'Функції LL — це `static inline` з однією-двома діями. Компілятор підставляє їх на місце виклику, тож викликів не лишається.'),
    ('Коли варто обрати HAL?', 'Для ініціалізації, для складних протоколів (I²C з тайм-аутами, USB), коли проєкт переноситимуть на інший STM32 і коли час виконання не критичний.'),
    ('Скільки часу забере виведення 50 символів на 115200? А на 921600?', '50·10/115200 = 4,34 мс; на 921600 у вісім разів менше — 0,54 мс.'),
    ('`printf("%.2f", x)` нічого не друкує замість числа. Чому?', 'newlib-nano за замовчуванням не має форматування дійсних чисел. Потрібен прапорець компонувальника `-u _printf_float` або виведення цілими числами.')])

# ================================================================= 4
n.md(r'''
---

# Налагодження: OpenOCD, GDB, SWO <a class="anchor" id="debug"></a>

''' + n.goals(['Пояснювати, як команда GDB доходить до ядра мікроконтролера',
               'Користуватися точками зупину й спостереження, оглядати стек викликів, змінні та регістри',
               'Обирати засіб налагодження, що не порушує роботи програми в реальному часі']) + n.concepts([
    ('GDB', 'Зневаджувач: знає ваш код (з ELF), перетворює «зупинитися на рядку 40» на адреси'),
    ('OpenOCD', 'Сервер-посередник: приймає команди GDB через порт 3333 і керує ST-Link'),
    ('Точка зупину (breakpoint)', 'Адреса, на якій ядро зупиниться перед виконанням інструкції'),
    ('Точка спостереження (watchpoint)', 'Адреса даних, звернення до якої зупинить ядро'),
    ('FPB, DWT', 'Вузли ядра Cortex-M4, що порівнюють адреси команд і даних'),
    ('ITM і SWO', 'Вузол ядра для передавання повідомлень і вивід (PB3), яким вони виходять')]))
n.code(r'''
ax = canvas(14.6, 4.2, (13, 3.8))
block(ax, .1, 1.5, 2.3, 1.5, 'GDB / VS Code\n+ файл .elf', BLUE); block(ax, 4.0, 1.5, 1.9, 1.5, 'OpenOCD', GREEN, 11); block(ax, 7.0, 1.5, 1.6, 1.5, 'ST-Link', ORANGE, 11)
block(ax, 10.3, .2, 4.1, 3.6, '', VIOLET, fill=.05); ax.text(12.35, 3.95, 'STM32G431', ha='center', fontsize=11, weight='bold')
block(ax, 10.5, 1.8, 1.4, .9, 'порт\nналагодж.', VIOLET, 9.5)
for y, t in ((2.95, 'ядро: зупинка, крок'), (2.1, 'FPB: точки зупину'), (1.25, 'DWT: дані'), (.4, 'ITM: повідомлення')): block(ax, 12.2, y, 2.1, .65, t, BLUE if y > .5 else GREEN, 8.8); arrow(ax, (11.9, 2.25), (12.2, y + .33)) if y > .5 else None
arrow(ax, (2.4, 2.25), (4.0, 2.25), text='TCP :3333', style='<|-|>'); arrow(ax, (5.9, 2.25), (7.0, 2.25), text='USB', style='<|-|>'); arrow(ax, (8.6, 2.45), (10.5, 2.45), text='SWDIO, SWCLK', style='<|-|>')
ax.plot([12.2, 7.8, 7.8], [.72, .72, 1.0], color=GREEN, lw=1.6); arrow(ax, (7.8, .9), (7.8, 1.5), GREEN); ax.text(9.2, .82, 'SWO (PB3)', ha='center', va='bottom', fontsize=9, color=GREEN); plt.show()
''')
n.md(r'''
Зневаджувачеві не потрібна допомога вашої програми. Через два проводи SWD апаратура ядра дає змогу зупинити його, прочитати регістри й пам'ять та виконати одну інструкцію. Програма при цьому лежить у Flash без змін.

Точки зупину у Flash — це справжні компаратори в кристалі, тому їхня кількість обмежена: у Cortex-M4 шість для адрес команд і чотири для точок спостереження. Якщо GDB повідомляє, що встановити ще одну не вдалося, видаліть зайві.

### Команди GDB <a class="anchor" id="gdb"></a>

У шаблоні потрібні два термінали: у першому `./run_openocd.sh`, у другому `./run_debug.sh`. Скрипт запускає `gdb-multiarch` з файлом ELF, під'єднується командою `target extended-remote localhost:3333` і зупиняє ядро на самому початку (`monitor reset halt`). У VS Code те саме робить клавіша **F5**.

| Команда | Скорочення | Що робить |
|---|---|---|
| `load` | | записати ELF у Flash |
| `monitor reset halt` | | скинути МК і зупинити (команда для OpenOCD) |
| `break main`, `break filter.c:42` | `b` | точка зупину на функції або рядку |
| `break uart.c:80 if len > 64` | | зупинитися, лише коли умова істинна |
| `tbreak main` | `tb` | одноразова точка |
| `watch gain`, `rwatch`, `awatch` | | зупинитися після зміни, читання, будь-якого звернення |
| `continue`, `next`, `step`, `finish` | `c`, `n`, `s`, `fin` | далі; рядок без входу у функцію; із входом; до виходу з функції |
| `print gain`, `print/x GPIOA->ODR` | `p` | надрукувати вираз (макроси CMSIS доступні завдяки `-g3`) |
| `set var gain = 8` | | змінити змінну на ходу |
| `x/8xw 0x20000000` | | 8 слів пам'яті шістнадцятково |
| `info registers`, `backtrace` | `i r`, `bt` | регістри ядра; ланцюжок викликів |
| `info breakpoints`, `delete 2` | `i b`, `d` | перелік точок; видалити |
| `disassemble /s` | | інструкції поряд із текстом програми |

Типовий початок сеансу (це перелік команд, які ви вводите; плати під час підготовки конспекту не було, тож відповідей GDB не наводимо — побачите їх у лабораторній роботі):

```
(gdb) load                       # записати прошивку
(gdb) monitor reset halt
(gdb) break my_led_blink         # зупинитися на вході у функцію
(gdb) continue
(gdb) backtrace                  # хто її викликав
(gdb) info args                  # з якими аргументами
(gdb) next
(gdb) print/x GPIOA->ODR         # що зараз на виходах порту
```

Команди, які повторюються щоразу, записують у файл і передають через `-x файл`.
''')
n.md(n.box('practice', 'зупинка ядра — подія для всього пристрою', r'''
Точка зупину зупиняє **ядро**, але не таймери, ШІМ і зовнішній світ. ШІМ далі працює з останнім коефіцієнтом заповнення, але регулятор його вже не змінює, тож перетворювач лишається без керування і може згоріти. Радіолінія втратить синхронізацію, а сторожовий таймер скине МК. Тому:

- біти вузла DBGMCU дозволяють зупиняти окремі таймери та сторожовий таймер разом з ядром, у HAL для цього є макроси `__HAL_DBGMCU_FREEZE_TIM1()`, `__HAL_DBGMCU_FREEZE_IWDG()`;
- силову частину під час покрокового налагодження живлять зниженою напругою з обмеженням струму;
- у процесах реального часу використовують засоби без зупинки: SWO, запис в ОЗП, імпульси на вільному виводі.
'''))
n.md(r'''
### ⚙️ Хто псує змінну: точка спостереження <a class="anchor" id="demo-watch"></a>

Змінна `mode` раптом набуває дивного значення, хоча в тексті її ніхто не змінює. Перечитувати всю програму довго, а от точка спостереження відповідає на запитання «*хто* пише за цією адресою?» одразу. Емулятор теж бачить кожен запис у пам'ять, тож відтворимо принцип: спостерігатимемо за адресою змінної й записуватимемо PC кожного запису.
''')
n.c('corrupt', r'''
#include "stm32g4xx.h"

static struct {
    int16_t  hist[8];                      /* лінія затримки фільтра */
    uint32_t mode;                         /* 1 — приймання */
} rx = {.mode = 1};
volatile int32_t out;
volatile uint32_t mode_seen;

static void hist_push(int16_t x)
{
    for (uint32_t i = 8; i > 0; i--) rx.hist[i] = rx.hist[i - 1];
    rx.hist[0] = x;
}

static int32_t average(void)
{
    int32_t s = 0;
    for (uint32_t i = 0; i < 8; i++) s += rx.hist[i];
    return s / 8;
}

int main(void)
{
    for (int16_t k = 1; k <= 12; k++) {
        hist_push((int16_t)(100 * k));
        out = average();
    }
    mode_seen = rx.mode;
    while (1) { __WFI(); }
}
''', '-O0')
n.code(r'''
f = fw['corrupt']; m = Board(f); hits = []; target = f.symbols['rx'][0] + 16                    # адреса поля mode: після 8 чисел по 2 байти
m.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, t, a, k, v, _: hits.append((uc.reg_read(A.UC_ARM_REG_PC), a, k, v & (1 << 8*k) - 1)), None, target, target + 3)
m.run(ms=1); print('rx.mode =', m.var('mode_seen'), '(очікували 1)\n')
seen = {}
for pc, a, k, v in hits: seen.setdefault(addr2line(f, pc), []).append(v)
for (fn, loc), vals in seen.items(): print(f'запис із {fn}(), {loc}: значення {vals[:6]}{"…" if len(vals) > 6 else ""}\n    ' + (line_of('corrupt', loc) if loc.startswith('main.c') else '(код запуску: копіювання .data)'))
''')
n.md(r'''
Перший запис законний: код запуску задав початкове значення. Решту робить цикл, який записує в `hist[8]`, елемент за межею масиву. На платі ту саму відповідь дали б дві команди: `watch rx.mode` і `continue`. (cppcheck із Лекції 4 знайшов би таку помилку навіть без запуску.)

### ⚙️ Виведення через SWO <a class="anchor" id="swo"></a>

Вузол ITM має 32 «порти». Програма записує байт за адресою порту, а апаратура сама передає його виводом SWO (PB3) до ST-Link. Процесор не чекає на передавання, якщо в буфері є місце. Порівняймо з UART: той самий рядок, та сама частота ядра.
''')
n.c('itm', r'''
#include "course.h"

volatile uint32_t c_uart, c_itm;
static const char text[] = "U = 1234 mV\r\n";

static void itm_puts(const char *s)
{
    while (*s) ITM_SendChar((uint32_t)*s++);       /* функція CMSIS; без зневаджувача одразу повертається */
}

int main(void)
{
    HAL_Init();
    clock_170mhz();
    console_init(115200);
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

    uint32_t t = DWT->CYCCNT;
    HAL_UART_Transmit(&huart2, (const uint8_t *)text, sizeof text - 1, 100);
    c_uart = DWT->CYCCNT - t;
    t = DWT->CYCCNT;
    itm_puts(text);
    c_itm = DWT->CYCCNT - t;
    while (1) { __WFI(); }
}
''', 'hal')
n.code(r'''
m = Board(fw['itm']).run(ms=4); print('UART:', repr(m.uart_text())); print('ITM: ', repr(m.itm_text()))
print(f'час процесора: UART {m.var("c_uart")} {noun(m.var("c_uart"), "такт")} ({m.var("c_uart")/170:.0f} мкс), ITM {m.var("c_itm")} {noun(m.var("c_itm"), "такт")} ({m.var("c_itm")/170:.2f} мкс)')
bits = 10*len(m.itm_text()); print(f'саме передавання через SWO зі швидкістю 2 Мбіт/с: ITM додає до кожного байта байт заголовка, тому {2*bits/2e6*1e6:.0f} мкс')
''')
n.md(r'''
Емулятор вважає буфер ITM завжди вільним, тож показує найкращий випадок. Насправді буфер малий, і довгий рядок змусить процесор чекати, але значно менше, ніж на UART 115200: за типових 2 Мбіт/с байт із заголовком передається за 10 мкс.

Щоб користуватися SWO на платі NUCLEO, запустіть `./run_openocd.sh`: скрипт налаштовує швидкість (команда `tpiu config`), вмикає порт 0 і записує повідомлення у файл `swo.log`. Умови: PB3 не зайнято іншою функцією, а частота ядра в скрипті збігається зі справжньою. Сюди можна спрямувати й увесь `printf`: достатньо викликати `ITM_SendChar(ch)` у функції `__io_putchar()`.

Підсумуймо засоби:

| Засіб | Вплив на час програми | Коли обирати |
|---|---|---|
| Покрокове виконання, точка зупину | програма стоїть | логічні помилки, ініціалізація |
| Точка спостереження | до спрацювання немає | «хто змінив змінну» |
| `printf` через UART | ≈ 87 мкс на символ | рідкісні повідомлення, робота без зневаджувача |
| ITM/SWO | мікросекунди | повідомлення в реальному часі |
| Імпульс на виводі та осцилограф | один-два такти | тривалість функцій і переривань |
| Буфер в ОЗП, який читають згодом | десятки тактів | послідовність подій перед збоєм |
''')
n.questions('налагодження', [
    ('Навіщо між GDB і ST-Link потрібен OpenOCD?', 'GDB знає мову C, символи та свій мережевий протокол, але не знає USB-протоколу ST-Link і способу запису Flash конкретного МК. OpenOCD перекладає одне в інше.'),
    ('Чому в прошивці Release зневаджувач «стрибає» рядками?', 'Оптимізатор переставив і об\'єднав інструкції, тож вони не йдуть у порядку рядків. Для покрокового налагодження збирають Debug (`-O0`) або `-Og`.'),
    ('Чим `watch x` кращий за десяток точок зупину?', 'Він спрацьовує на сам факт зміни змінної, хоч би який код її змінив: переривання, бібліотека або вихід за межі сусіднього масиву.'),
    ('Під\'єднали датчик по SPI до PB3, і SWO зник. Чому?', 'PB3 — спільний вивід SWO і SPI1_SCK (альтернативна функція). Щойно його налаштовано для SPI, ITM не має виходу. Оберіть інші виводи.')])

# ================================================================= 5
n.md(r'''
---

# HardFault: від регістрів до рядка програми <a class="anchor" id="hardfault"></a>

''' + n.goals(['Пояснювати, які помилки спричиняють виняток HardFault, а які минають непоміченими',
               'Читати регістри CFSR і BFAR та кадр, збережений у стеку',
               'Знаходити рядок програми за адресою за допомогою <code>addr2line</code>']) + n.concepts([
    ('HardFault', 'Виняток ядра: сталася помилка, яку неможливо обробити інакше'),
    ('CFSR', 'Configurable Fault Status Register: бітами повідомляє причину'),
    ('BFAR', 'Bus Fault Address Register: адреса, звернення до якої не вдалося (якщо біт <code>BFARVALID</code> = 1)'),
    ('Кадр винятку (exception frame)', '8 слів, які апаратура кладе у стек під час входу в обробник: R0–R3, R12, LR, PC, xPSR'),
    ('<code>addr2line</code>', 'Програма, що за адресою коду і файлом ELF називає функцію та рядок')]))
n.md(r'''
Програма працювала — і раптом усе завмерло. Зневаджувач показує `HardFault_Handler`, нескінченний цикл. Ядро натрапило на те, чого не може виконати: читання за адресою, де немає жодної пам'яті, недійсну інструкцію, перехід не туди.

Початківець у цю мить натискає скидання. Але ядро **вже записало протокол події**:

1. **CFSR** (адреса `0xE000ED28`) — що сталося;
2. **BFAR** (`0xE000ED38`) — за якою адресою;
3. **стек** — де саме: серед восьми збережених слів є PC інструкції, що спричинила помилку, і LR, який зазвичай показує, звідки викликали функцію.
''')
n.code(r'''
CFSR_BITS = [(25, 'DIVBYZERO', 'ділення на нуль (лише якщо ввімкнено перевірку)'), (24, 'UNALIGNED', 'невирівняне звернення'), (19, 'NOCP', 'інструкція FPU, а доступ до FPU не дозволено'), (18, 'INVPC', 'неправильне повернення з переривання'),
             (17, 'INVSTATE', 'перехід за парною адресою (немає ознаки Thumb)'), (16, 'UNDEFINSTR', 'невідома інструкція'), (15, 'BFARVALID', 'у BFAR — справжня адреса'), (12, 'STKERR', 'не вдалося зберегти кадр у стеку'), (10, 'IMPRECISERR', 'помилка запису, PC неточний'),
             (9, 'PRECISERR', 'помилка звернення до даних, PC точний'), (8, 'IBUSERR', 'не вдалося прочитати інструкцію'), (7, 'MMARVALID', 'у MMFAR — справжня адреса'), (1, 'DACCVIOL', 'заборонене звернення до даних'), (0, 'IACCVIOL', 'виконання забороненої адреси')]
def cfsr_text(v): return [f'{nm}: {t}' for b, nm, t in CFSR_BITS if v >> b & 1]
bitfield([(b, b, nm, ORANGE if b >= 16 else RED if b >= 8 else BLUE) for b, nm, _ in CFSR_BITS], 'SCB->CFSR (0xE000ED28): угорі UsageFault, унизу ліворуч BusFault, унизу праворуч MemManage', figsize=(12, 4.2)); plt.show()

ax = canvas(12, 3.2, (11, 3)); names = ['R0', 'R1', 'R2', 'R3', 'R12', 'LR', 'PC', 'xPSR']
for i, nm in enumerate(names): block(ax, .3 + 1.35*i, 1.3, 1.35, .8, nm, RED if nm == 'PC' else ORANGE if nm == 'LR' else BLUE, 12); ax.text(.3 + 1.35*i + .67, 1.12, f'SP + 0x{4*i:02X}', ha='center', va='top', fontsize=8.5, color=GRAY)
ax.text(.3, 2.3, '← вершина стека (SP), менші адреси', fontsize=9.5, color=GRAY); ax.text(8.8, .45, 'інструкція з помилкою', ha='center', fontsize=9.5, color=RED); arrow(ax, (8.95, .62), (8.98, .88), RED); ax.text(5.3, .45, 'звідки викликали', ha='center', fontsize=9.5, color=ORANGE); arrow(ax, (6.3, .62), (7.2, .88), ORANGE); ax.set_title('Кадр винятку в стеку', fontsize=12); plt.show()
''')
n.md(r'''
### ⚙️ Розслідування <a class="anchor" id="demo-fault"></a>

У програмі структура фільтра містить вказівник на таблицю коефіцієнтів. Одного разу його забули правильно заповнити. Обробник `HardFault_Handler` тут не просто зациклюється: він бере вершину стека й копіює протокол у змінні. Кілька рядків асемблера потрібні, щоб дізнатися, який зі стеків використовувався (MSP чи PSP), доки компілятор ще нічого не поклав зверху.
''')
n.c('crash', r'''
#include "stm32g4xx.h"

typedef struct { int32_t gain; const int16_t *taps; } filter_t;

volatile uint32_t frame[8], cfsr, bfar;            /* протокол збою */
volatile int32_t out;

__attribute__((used)) void fault_report(const uint32_t *sp)
{
    for (int i = 0; i < 8; i++) frame[i] = sp[i];  /* R0-R3, R12, LR, PC, xPSR */
    cfsr = SCB->CFSR;
    bfar = SCB->BFAR;
    while (1) { __WFI(); }                         /* тут зупиниться зневаджувач */
}

__attribute__((naked)) void HardFault_Handler(void)
{
    __asm volatile ("tst lr, #4        \n"         /* біт 2 LR: який стек використовувався */
                    "ite eq            \n"
                    "mrseq r0, msp     \n"
                    "mrsne r0, psp     \n"
                    "b fault_report    \n");
}

__attribute__((noinline)) int32_t filter_tap(const filter_t *f, uint32_t i, int32_t x)
{
    int32_t y = x * f->gain;
    y += f->taps[i];
    return y;
}

int main(void)
{
    static const int16_t taps[4] = {10, 20, 30, 40};
    filter_t good = {2, taps};
    filter_t bad  = {2, (const int16_t *)0x30000000};   /* тут немає жодної пам'яті */

    out = filter_tap(&good, 1, 100);
    out = filter_tap(&bad, 3, 100);
    while (1) { __WFI(); }
}
''')
n.code(r'''
f = fw['crash']; m = Board(f).run(ms=1); fr = m.var('frame')
print('остання правильна відповідь out =', m.var('out')); print('\nПРОТОКОЛ'); print(*[f'  {nm:<5}= 0x{v:08X}' for nm, v in zip(names, fr)], sep='\n')
print(f'  CFSR = 0x{m.var("cfsr"):08X}  →  ' + '; '.join(cfsr_text(m.var('cfsr')))); print(f'  BFAR = 0x{m.var("bfar"):08X}')
fn, loc = addr2line(f, fr[6]); print(f'\narm-none-eabi-addr2line -f -e fw.elf 0x{fr[6]:08X}\n  {fn}\n  {loc}:   {line_of("crash", loc)}')
fn2, loc2 = addr2line(f, (fr[5] & ~1) - 2); print(f'виклик зроблено з {fn2}(), {loc2}:   {line_of("crash", loc2)}')
print(f'\nперевірка: 0x30000000 + 3·2 = 0x{0x30000000 + 6:08X}, BFAR = 0x{m.var("bfar"):08X}')
''', hidden=False)
n.md(r'''
Повна картина: функція `filter_tap`, читання `taps[i]`, адреса `0x30000006`, індекс 3 по 2 байти, виклик з іншим фільтром. Лишилося спитати, хто заповнював `bad`.

Послідовність дій на платі така сама:

1. зупинити ядро й прочитати CFSR та BFAR: `p/x SCB->CFSR`, `p/x SCB->BFAR`;
2. узяти PC з кадру: `x/8xw $msp` (одразу після входу в обробник);
3. `info line *0x…` або `arm-none-eabi-addr2line -e build/Debug/STM32_C_Template.elf 0x…`.

Для приладу, що працює далеко від вас, `fault_report()` зберігає протокол у секції `.noinit` (Лекція 5) і скидає МК викликом `NVIC_SystemReset()`, а після запуску програма надсилає його в термінал або радіоканалом. Файл ELF кожної випущеної версії треба **зберегти**: без нього адреса нічого не скаже.

Зауваження про шаблон: CubeMX задає для Release прапорець `-g0`, тож `addr2line` назве лише функцію, без рядка. Додайте в кореневий `CMakeLists.txt` рядок `target_compile_options(${CMAKE_PROJECT_NAME} PRIVATE -g)`: прошивка від цього не зміниться (Лекція 4), а протокол збою стане зрозумілим.

### 🔬 Різні помилки — різні ознаки <a class="anchor" id="demo-faults"></a>

Оберіть помилку. Зверніть увагу на дві останні: HardFault не стається, а результат неправильний.
''')
n.code(r'''
HANDLER = src['crash'][:src['crash'].index('__attribute__((noinline))')]
FAULTS = {'читання за адресою без пам\'яті': 'out = *(volatile int32_t *)0x30000000;', 'невідома інструкція': '__asm volatile ("udf #0");',
          'читання за вказівником NULL': 'const int32_t *volatile p = NULL; out = *p;', 'ділення на нуль': 'volatile int32_t d = 0; out = 100 / d;'}
def fault_demo(kind=list(FAULTS)[0]):
    src['_f'] = HANDLER + 'int main(void)\n{\n    out = -1;\n    ' + FAULTS[kind].replace('; out', ';\n    out') + '\n    while (1) { __WFI(); }\n}\n'
    f = build('#include <stddef.h>\n' + src['_f'].lstrip('\n')); src['_f'] = '#include <stddef.h>\n' + src['_f'].lstrip('\n'); m = Board(f).run(ms=1)
    print('код:', FAULTS[kind])
    if m.log:
        c = m.var('cfsr'); fn, loc = addr2line(f, m.var('frame')[6]); print(f'HardFault! CFSR = 0x{c:08X}: ' + '; '.join(cfsr_text(c)))
        if c >> 15 & 1: print(f'BFAR = 0x{m.var("bfar"):08X}')
        print(f'рядок {loc}: {line_of("_f", loc)}')
    else: v = m.var('out') & 0xFFFFFFFF; print(f'HardFault не стався. out = {m.var("out")} = 0x{v:08X}' + (f'  ← це перше слово таблиці векторів, _estack = 0x{f.symbols["_estack"][0]:08X}' if 'NULL' in kind else ''))
interact(fault_demo, kind=widgets.Dropdown(options=list(FAULTS), description='помилка', layout=widgets.Layout(width='420px')));
''')
n.md(r'''
Два останні випадки характерні саме для STM32:

- **NULL — дійсна адреса.** За адресою 0 видно початок Flash (Лекція 2), тому читання за нульовим вказівником повертає вміст таблиці векторів, а не помилку. Перевіряйте вказівники явно. Зупиняти програму за такого звернення може модуль захисту пам'яті MPU.
- **Ділення на нуль за замовчуванням дає 0.** Виняток з'явиться, якщо під час запуску встановити біт `SCB->CCR |= SCB_CCR_DIV_0_TRP_Msk;`. У версії Debug це варто робити завжди.

Окремо про **запис** за неправильною адресою. Ядро кладе дані в буфер запису й іде далі, а помилка надходить через кілька інструкцій. Тоді в CFSR буде `IMPRECISERR`, BFAR недійсний, а PC показує трохи далі за місце помилки. Щоб отримати точну адресу, на час пошуку вимикають буфер: `SCnSCB->ACTLR |= SCnSCB_ACTLR_DISDEFWBUF_Msk;`. Наш емулятор цієї особливості не моделює і завжди показує точну помилку.
''')
n.md(n.box('mistake', 'HardFault одразу після ввімкнення переривання', r'''
Якщо програма зупинилася в нескінченному циклі, спершу з'ясуйте, у **якому**. `Default_Handler` — це не HardFault, а переривання, для якого немає обробника: помилка в імені функції або зайвий `HAL_NVIC_EnableIRQ()`. Номер винятку лежить у молодших 9 бітах регістра xPSR (`p $xPSR & 0x1FF`): 3 — HardFault, 15 — SysTick, від 16 — переривання периферії з номером на 16 меншим.
'''))
n.questions('HardFault', [
    ('У кадрі PC = 0x08001234. Чому перед командою `addr2line` треба мати ELF саме цієї збірки?', 'Після будь-якої зміни коду адреси зсуваються. Інший ELF назве інший рядок, і пошук піде хибним слідом.'),
    ('CFSR = 0x00020000. Що сталося і де шукати?', 'Біт 17 — INVSTATE: ядро спробувало перейти за парною адресою без ознаки Thumb. Найчастіше — виклик через зіпсований або незаповнений вказівник на функцію. PC тут показує вже хибну адресу, тож дивляться на LR.'),
    ('CFSR показує IMPRECISERR. Чи можна вірити BFAR і PC?', 'BFAR недійсний, PC показує інструкцію після справжньої. Треба вимкнути буфер запису та повторити дослід або переглянути записи трохи вище.'),
    ('Чому програма, що читає за вказівником NULL, не впала?', 'Адреса 0 на STM32 — це псевдонім початку Flash. Прочитано таблицю векторів.')])

# ================================================================= 6
n.md(r'''
---

# Git для прошивок <a class="anchor" id="git"></a>

''' + n.goals(['Зберігати історію проєкту малими зрозумілими комітами',
               'Розрізняти, що зберігати в git, а що ні',
               'Визначати, з якого коміту зібрано прошивку в приладі, і знаходити коміт, що зламав її']) + n.concepts([
    ('Репозиторій (repository)', 'Тека проєкту разом з усією її історією'),
    ('Коміт (commit)', 'Збережений стан проєкту з поясненням і унікальним ідентифікатором'),
    ('Гілка (branch)', 'Окрема лінія розробки, яку згодом об\'єднують з основною'),
    ('Тег (tag)', 'Стала назва коміту, наприклад <code>v1.2.0</code> для випущеної версії'),
    ('<code>.gitignore</code>', 'Перелік файлів, яких git не помічає')]))
n.md(r'''
Прошивка вчора працювала, сьогодні — ні. Що змінилося? Якщо відповідь «багато чого», попереду довгий вечір. Git відповідає точно: ось ці рядки. Щоденний набір команд невеликий:

```bash
git status                          # що змінено
git diff                            # які саме рядки
git add Core/Src/filter.c Core/Inc/filter.h CMakeLists.txt
git commit -m "Додати IIR-фільтр для каналу АЦП"
git log --oneline                   # історія
git switch -c uart-dma              # нова гілка для досліду
git restore Core/Src/main.c         # відкинути зміни у файлі (незворотно!)
```

Правила, що окуповуються в проєктах STM32:

| Правило | Чому |
|---|---|
| Один коміт — одна думка, і він збирається | легко зрозуміти, скасувати, знайти винуватця |
| Коміт **перед** генерацією в CubeMX і окремий коміт після | видно, що змінила програма, а що ви |
| Зберігати `.ioc`, `.ld`, `Drivers/`, `CMakeLists.txt` | без них прошивку не відтворити |
| Не зберігати `build/`, `*.o`, особисті налаштування редактора | вони відтворюються і лише засмічують історію |
| Не зберігати паролі та ключі | з історії їх важко вилучити, вважайте такий ключ розкритим |
| Тег для кожної версії, записаної у прилади, і поряд її ELF | інакше протокол HardFault нічим розшифрувати |

### Версія всередині прошивки

Прилад має сам повідомляти, з якого коміту його зібрано. Нехай CMake передасть опис коміту макросом:

```cmake
execute_process(COMMAND git describe --always --dirty --tags
    WORKING_DIRECTORY ${CMAKE_SOURCE_DIR} OUTPUT_VARIABLE FW_VERSION OUTPUT_STRIP_TRAILING_WHITESPACE)
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE FW_VERSION="${FW_VERSION}")
```

Команда `git describe` дає рядок на зразок `v1.2.0-3-g5ea6aaf-dirty`: три коміти після версії 1.2.0, ідентифікатор `5ea6aaf`, а `dirty` означає, що були ще незбережені зміни. У програмі лишається надрукувати його під час запуску. (CMake виконує цю команду лише під час налаштування проєкту, тож перед випуском версії збирайте начисто.)
''')
n.code(r'''
ver = """
#include "course.h"
#include <stdio.h>
#ifndef FW_VERSION
#define FW_VERSION "невідома"
#endif
int main(void)
{
    HAL_Init(); clock_170mhz(); console_init(115200);
    printf("Receiver %s, built %s\\r\\n", FW_VERSION, __DATE__);
    while (1) { __WFI(); }
}
"""
f = build(ver, hal=True, defs=['FW_VERSION="v1.2.0-3-g5ea6aaf"']); print('термінал:', Board(f).run(ms=6).uart_text().strip())
b = f.bin(); i = b.find(b'v1.2.0'); print(f'той самий рядок усередині .bin, зміщення 0x{i:X}:', b[i:b.index(0, i)].decode())
''', hidden=False)
n.md(r'''
### Пошук коміту, що зламав прошивку

Версія `v1.2.0` працювала, теперішня — ні, а між ними 200 комітів. Перевіряти всі не потрібно. Команда `git bisect` ділить проміжок навпіл: ви перевіряєте середній коміт, кажете `good` або `bad`, і половина відпадає. Кількість перевірок

$$k = \lceil \log_2 N \rceil,$$

тобто для 200 комітів — лише 8.

```bash
git bisect start
git bisect bad                      # теперішній стан не працює
git bisect good v1.2.0              # ця версія працювала
# зібрати, записати, перевірити → git bisect good або git bisect bad, і так до відповіді
git bisect reset                    # повернутися
```

Тут стає зрозуміло, навіщо правило «кожен коміт збирається»: коміт, який не збирається, перевірити неможливо.
''')
n.md(n.box('practice', 'перший коміт у навчальному проєкті', r'''
На сторінці шаблону в GitHub натисніть *Use this template*: ви отримаєте власний репозиторій із чистою історією. Далі: змінити назву проєкту, зібрати, переконатися, що світлодіод блимає, і зробити перший коміт «Шаблон збирається і працює на платі». Тепер у вас завжди є точка, до якої можна повернутися.
'''))
n.questions('git', [
    ('Чому теку `build/` не зберігають у git, а `Drivers/` зберігають?', '`build/` повністю відтворюється командою збирання. `Drivers/` — вихідний код конкретної версії HAL; інша версія може дати іншу поведінку прошивки.'),
    ('Прилад повідомив версію `v1.2.0-3-g5ea6aaf-dirty`. Чи можна точно відтворити цю прошивку?', 'Ні: `dirty` означає, що під час збирання були незбережені в git зміни. Такі прошивки не випускають.'),
    ('Скільки перевірок зробить `git bisect` для 1000 комітів?', '$\\lceil\\log_2 1000\\rceil = 10$.'),
    ('CubeMX змінив 40 файлів, і програма перестала працювати. Що робити?', 'Якщо перед генерацією був коміт, `git diff` покаже всі зміни, а `git restore` поверне будь-який файл. Насамперед перевіряють, чи не зник код поза блоками USER CODE.')])

n.problems('проєкт і налагодження', [
    ('У перериванні таймера з частотою 1 кГц викликають `printf("%d\\r\\n", x)` для чотиризначного числа, швидкість 115200. Яку частку часу займає виведення? Яка найменша стандартна швидкість дасть менш ніж 10 %?',
     r'''Символів 6 (4 цифри, `\r`, `\n`): $t = 60/115200 = 521$ мкс, тобто 52 % періоду 1 мс. Для 10 % потрібно $60/B < 100$ мкс, $B > 600\,000$: найближча поширена швидкість — 921600 (65 мкс, 6,5 %). Краще рішення — не блокувати: покласти рядок у буфер і передавати його через DMA.'''),
    ('Протокол збою: CFSR = 0x00008200, BFAR = 0x4C002C14, PC = 0x080015A6. Розшифруйте й запропонуйте наступні кроки.',
     r'''Біти 9 (PRECISERR) і 15 (BFARVALID): точна помилка шини, адреса в BFAR справжня. За адресою 0x4C002C14 у STM32G431 нічого немає, тож найімовірніше зіпсовано вказівник або індекс масиву вийшов далеко за межі. Кроки: `addr2line` для PC; за дизасемблером знайти регістр із базовою адресою; у кадрі подивитися його значення (якщо це R0–R3, R12); точка спостереження на змінну, з якої взято вказівник.'''),
    ('Функція `HAL_GPIO_WritePin()` триває 12 тактів, прямий запис у `BSRR` — 2. Програмний SPI передає 8 бітів, на кожен потрібно 3 записи виводів і ще 6 тактів логіки. Порівняйте швидкості передавання при 170 МГц.',
     r'''HAL: $3\cdot 12 + 6 = 42$ такти на біт, $170/42 \approx 4{,}0$ Мбіт/с. Регістри: $3\cdot 2 + 6 = 12$ тактів, $170/12 \approx 14{,}2$ Мбіт/с. Апаратний SPI (Лекція 11) швидший за обидва й не займає процесора.'''),
    ('Ви додали `filter.c` і `filter.h`, але отримали `undefined reference`; додавши файл до `target_sources`, отримали `multiple definition of \'state\'`. Поясніть обидві помилки.',
     r'''Перша: компілятор бачив прототип, але файл із тілом функції не збирався. Друга: у `filter.h` визначено змінну (`iir_t state;`), і її отримали обидві одиниці трансляції — `main.c` і `filter.c`. У заголовку лишити `extern iir_t state;`, визначення перенести у `filter.c`; а якщо змінна потрібна лише фільтру, зробити її там `static` і прибрати із заголовка.'''),
    ('Поясніть, як за допомогою вільного виводу та осцилографа виміряти тривалість обробника переривання й завантаження процесора ним.',
     r'''Першим рядком обробника записати 1 у вивід через `BSRR`, останнім — 0. Осцилограф покаже імпульс тривалістю $t_{ISR}$ і період $T$; завантаження $t_{ISR}/T$. Не враховано вхід і вихід з переривання (по 12 і близько 10 тактів), їх додають вручну. Користуватися `HAL_GPIO_WritePin` теж можна, але її тривалість додасться до результату.''')])

n.finish('від шаблону до знайденої помилки', r'''
- У проєкті є **згенерований код, бібліотеки й ваш код**. CubeMX зберігає лише текст між `USER CODE BEGIN/END`; свої функції тримайте у власних файлах.
- **CMake** з опису проєкту створює план, **Ninja** виконує лише ті кроки, входи яких змінилися. Новий файл `.c` треба додати до `target_sources`.
- CMSIS і LL дають майже однаковий код, HAL — більший і повільніший, зате з перевірками та готовими операціями. Ініціалізація — HAL, гарячі місця — регістри. **Вирішує вимірювання.**
- `printf` через UART блокує програму на $10n/\text{baud}$ секунд; `%f` потребує `-u _printf_float`.
- GDB → OpenOCD → ST-Link → SWD: точки зупину, **точки спостереження** (`watch`), огляд стека. Для реального часу — SWO та імпульси на виводі.
- HardFault має протокол: **CFSR — що, BFAR — за якою адресою, PC з кадру — де**. Рядок називає `addr2line` за ELF тієї самої збірки.
- Малі коміти, коміт перед генерацією CubeMX, версія з `git describe` усередині прошивки, збережений ELF кожної випущеної версії.
''', ['Pakhaliuk B. STM32 C Template: an STM32CubeMX, CMake and OpenOCD firmware project for the STM32G431. — 2026. — https://doi.org/10.5281/zenodo.25626041',
      'OpenOCD User\'s Guide. — https://openocd.org/doc/html/index.html',
      'Chacon S., Straub B. Pro Git. — 2nd ed. — Apress, 2014. — https://git-scm.com/book/uk/v2'])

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

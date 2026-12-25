from nbgen import *

MAIN_C = open(os.path.join(REPO, 'firmware', 'labs', 'lab5', 'main.c'), encoding='utf-8').read()     # розв'язаний приклад — один файл для зошита й для плати
CHECKS_PY = r'''
OUT_PINS = ('PA5', 'PB0', 'PB1', 'PB2', 'PB10')

class Report:
    """Протокол випробування: need(вимога, виконано, подробиця)."""
    def __init__(self, firmware): self.fw, self.rows, self.boards = firmware, [], []
    def board(self): m = Board(self.fw); self.boards.append(m); return m
    def need(self, name, ok, info=''): self.rows.append((name, bool(ok), str(info)))
    def alive(self): return any(m.uart_text() or any(len(m.trace(p)) > 1 for p in OUT_PINS) for m in self.boards)
    def finish(self):
        w = sorted({t for m in self.boards for _, t in m.warnings} | {t.split(';')[0] for m in self.boards for _, t in m.log})
        self.need('немає звернень до периферії без тактування та HardFault', not w, '; '.join(w)); return self
    def ok(self): return self.alive() and all(r[1] for r in self.rows)
    def show(self):
        if not self.alive(): print('⬜ Ще не виконано: прошивка нічого не робить з виводами й не надсилає даних.'); return
        for name, ok, info in self.rows: print('✅' if ok else '⚠️', name + (f': {info}' if info else ''))
        k = sum(r[1] for r in self.rows); print(f'\nВиконано вимог: {k} з {len(self.rows)}' + ('. Усі перевірки пройдено.' if k == len(self.rows) else ''))

def pulses(m, pin, t0=0.0, t1=None):
    """[(початок, тривалість)] завершених імпульсів високого рівня на виводі, що почалися в [t0, t1)."""
    out, a = [], None
    for t, v in m.trace(pin):
        if v: a = t
        elif a is not None: out.append((a, t - a)); a = None
    return [(a, d) for a, d in out if t0 <= a < (t1 or m.t)]

def level_at(m, pin, t): return next((v for x, v in reversed(m.trace(pin)) if x <= t), 0)
def lines(m): return [s.strip() for s in m.uart_text().replace('\r', '\n').split('\n') if s.strip()]
def ask(m, text, wait=30):
    """Надіслати команду й повернути рядки, що з'явилися у відповідь."""
    k = len(m.uart_bytes()); m.uart_send(text + '\r'); m.run(ms=wait); return [s.strip() for s in m.uart_bytes()[k:].decode('utf-8', 'replace').replace('\r', '\n').split('\n') if s.strip()]
def b1(m, t, dur=.08, bounce=3): m.press(t, dur, bounce=bounce)
def s2(m, t, dur=.08, bounce=3): m.press(t, dur, pin='PB4', bounce=bounce, active=0)
def number(s, rx): x = re.search(rx, s or ''); return float(x[1]) if x else None
ms = lambda t: f'{t*1e3:.0f} мс'

def check_1(r):
    """Тренажер реакції."""
    m = r.board(); m.run(ms=30); pause = []; got = []
    for react in (.234, .157):
        t0 = m.t + .02; b1(m, t0); k = len(lines(m)); on = None
        while m.t < t0 + 3.4 and on is None: m.run(ms=50); on = next((t for t, v in m.trace('PA5') if v and t > t0 + .3), None)
        if on is None: r.need('LD2 засвічується через 1–3 с після B1', False, 'LD2 не засвітився'); return r.finish()
        pause.append(on - t0); b1(m, on + react); m.run(ms=(on + react + .3 - m.t)*1e3); got.append((react*1e3, number(' '.join(lines(m)[k:]), r'time=(\d+) ms'))); m.run(ms=370)
    r.need('пауза до LD2 — від 1 до 3 с', all(.98 <= p <= 3.03 for p in pause), ', '.join(f'{p:.2f} с' for p in pause)); r.need('паузи двох раундів різні', abs(pause[0] - pause[1]) > .02)
    r.need('час реакції виміряно з точністю ±10 мс', all(b is not None and abs(a - b) <= 10 for a, b in got), '; '.join(f'{a:.0f} мс → ' + ('немає time=… ms' if b is None else f'{b:.0f}') for a, b in got)); r.need('після натискання LD2 гасне', not m.level('PA5'))
    m = r.board(); b1(m, .05); b1(m, .5); m.run(ms=3900); r.need('передчасне натискання → false start, LD2 не світиться', lines(m) == ['false start'] and not pulses(m, 'PA5', .2) and not m.level('PA5'), lines(m))
    m = r.board(); b1(m, .05); m.run(ms=4400); p = pulses(m, 'PA5', .3); r.need('без реакції LD2 гасне через 1 с → too slow', lines(m) == ['too slow'] and len(p) == 1 and abs(p[0][1] - 1) < .01, f"{lines(m)}, LD2 {[ms(d) for _, d in p]}"); return r.finish()

def check_2(r):
    """Метроном."""
    def beats(m, t0): p = pulses(m, 'PA5', t0); return p, (p[-1][0] - p[0][0])/(len(p) - 1) if len(p) > 1 else 0
    m = r.board(); m.run(ms=700); r.need('після запуску мовчить', len(m.trace('PA5')) <= 1); b1(m, .75); m.run(ms=4600); p, T = beats(m, .7)
    r.need('типово 120 ударів за хвилину', abs(T/.5 - 1) < .002, f'період {T*1e3:.1f} мс'); r.need('імпульс LD2 — 50 мс', p and all(abs(d - .05) < .003 for _, d in p), ms(p[0][1]) if p else '')
    a = pulses(m, 'PB0', .7); ok = len(p) >= 8 and len(a) == math.ceil(len(p)/4) and all(abs(a[i][0] - p[4*i][0]) < .002 for i in range(len(a))); r.need('акцент PB0 на кожному четвертому ударі, починаючи з першого', ok, f'ударів {len(p)}, акцентів {len(a)}')
    q = ask(m, 'bpm 130'); m.run(ms=1000); t = m.t; m.run(ms=6500); _, T = beats(m, t); r.need('bpm 130 → ok, середній період 461,54 мс без накопичення похибки', q == ['ok'] and abs(T/(60/130) - 1) < .0005, f'{q}, {T*1e3:.2f} мс')
    q = ask(m, 'bpm 300') + ask(m, 'bpm 39') + ask(m, 'tempo'); m.run(ms=900); t = m.t; m.run(ms=2500); _, T = beats(m, t); r.need('неправильні команди → error, темп не змінюється', q == ['error']*3 and abs(T/(60/130) - 1) < .002, f'{q}, {T*1e3:.1f} мс')
    b1(m, m.t + .01); m.run(ms=600); t = m.t; m.run(ms=1500); r.need('повторне натискання B1 зупиняє', not pulses(m, 'PA5', t) and not m.level('PA5')); return r.finish()

def check_3(r):
    """Кодовий замок."""
    def enter(m, code, gap=.25):
        t = m.t + .02
        for c in code: (b1 if c == '1' else s2)(m, t); t += gap
        m.run(ms=(t - m.t)*1e3 + 60)
    m = r.board(); m.run(ms=50); enter(m, '1221'); m.run(ms=1200); p = pulses(m, 'PB0'); r.need('код 1-2-2-1 відчиняє PB0 на 1 с', len(p) == 1 and abs(p[0][1] - 1) < .02, [ms(d) for _, d in p]); r.need('повідомлення open', lines(m) == ['open'], lines(m))
    enter(m, '1222'); n = len(pulses(m, 'PB0')); r.need('хибний код → wrong, замок зачинено', lines(m)[1:] == ['wrong'] and n == 1 and not m.level('PB0'), lines(m)[1:])
    enter(m, '12'); m.run(ms=2300); enter(m, '1221'); m.run(ms=1200); r.need('пауза понад 2 с скидає введене', lines(m)[2:] == ['open'], lines(m)[2:])
    m = r.board(); m.run(ms=50)
    for _ in range(3): enter(m, '2222')
    r.need('три помилки поспіль → blocked', lines(m) == ['wrong', 'wrong', 'wrong', 'blocked'] or lines(m) == ['wrong', 'wrong', 'blocked'], lines(m)); k = len(lines(m)); enter(m, '1221'); r.need('під час блокування код не діє', not pulses(m, 'PB0') and not m.level('PB0') and len(lines(m)) == k)
    m.run(ms=5200); enter(m, '1221'); m.run(ms=1200); r.need('через 5 с замок знову працює', len(pulses(m, 'PB0')) == 1 and lines(m)[-1:] == ['open']); return r.finish()

MORSE = {'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.', 'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..', 'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.', 'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-', 'Y': '-.--', 'Z': '--..',
         '0': '-----', '1': '.----', '2': '..---', '3': '...--', '4': '....-', '5': '.....', '6': '-....', '7': '--...', '8': '---..', '9': '----.'}
def decode_morse(p, unit):
    """Незалежний декодер: (текст, найбільше відхилення елемента від цілого числа одиниць, мс)."""
    back = {v: k for k, v in MORSE.items()}; text = sym = ''; err = 0
    for i, (a, d) in enumerate(p):
        n = 1 if d < 2*unit else 3; sym += '.-'[n == 3]; err = max(err, abs(d - n*unit)); gap = p[i + 1][0] - a - d if i + 1 < len(p) else 9
        if i + 1 < len(p): k = min((1, 3), key=lambda x: abs(gap - x*unit)); err = max(err, abs(gap - k*unit))
        if gap > 2*unit: text += back.get(sym, '?'); sym = ''
    return text, err*1e3

def check_4(r):
    """Маяк Морзе."""
    m = r.board(); m.run(ms=300); r.need('до натискання LD2 не світиться', len(m.trace('PA5')) <= 1); b1(m, .35); m.run(ms=3300); s, e = decode_morse(pulses(m, 'PA5'), .1); r.need('B1 → TEST, одиниця 100 мс', s == 'TEST' and e <= 3, f'прийнято «{s}», відхилення {e:.1f} мс')
    q = ask(m, 'call UR5XYZ') + ask(m, 'wpm 24'); t = m.t; b1(m, t + .02); b1(m, t + .6); m.run(ms=4600); p = pulses(m, 'PA5', t); s, e = decode_morse(p, .05); r.need('call UR5XYZ і wpm 24 → ok', q == ['ok', 'ok'], q)
    r.need('позивний UR5XYZ, одиниця 1200/24 = 50 мс', s[:6] == 'UR5XYZ' and e <= 3, f'прийнято «{s}», відхилення {e:.1f} мс'); r.need('натискання під час передавання ігнорується', s == 'UR5XYZ', s)
    q = ask(m, 'wpm 60') + ask(m, 'call AB*1') + ask(m, 'hello'); r.need('неправильні команди → error', q == ['error']*3, q); t = m.t; b1(m, t + .02); m.run(ms=4600); s, e = decode_morse(pulses(m, 'PA5', t), .05); r.need('після помилок позивний і швидкість не змінилися', s == 'UR5XYZ' and e <= 3, s); return r.finish()

def check_5(r):
    """Термостат: 10 мВ/°C на PA0."""
    noise = lambda t: .002*math.sin(2*math.pi*731*t) + .002*math.sin(2*math.pi*1913*t + 1)
    T = lambda t: 20 + 8*min(t, 1) if t < 1.2 else max(28 - 8*(t - 1.2), 20)                                    # 20 → 28 → 20 °C
    m = r.board(); m.analog('PA0', lambda t: T(t)/100 + noise(t)); m.run(ms=2300); p = pulses(m, 'PB0'); tr = [t for t, v in m.trace('PB0')][1:]
    off = T(p[0][0] + p[0][1]) if p else 0; on = next((T(t) for t, v in m.trace('PB0') if v and t > 1.2), 0)
    r.need('холодно (20 °C) → нагрівач PB0 увімкнено', level_at(m, 'PB0', .1)); r.need('вимикається вище 26 °C', abs(off - 26) < .5, f'{off:.1f} °C'); r.need('вмикається нижче 24 °C', abs(on - 24) < .5, f'{on:.1f} °C'); r.need('шум не спричиняє зайвих перемикань', len(tr) == 3, f'перемикань {len(tr)}')
    q = ask(m, 'get'); x = number(' '.join(q), r'^T=(\d+\.\d) heater=1$'); r.need('get → T=20.0 heater=1', x is not None and abs(x - 20) < .6, q)
    q = ask(m, 'set 15') + ask(m, 'set 99') + ask(m, 'sett 20'); m.run(ms=100); r.need('set 15 → ok, нагрівач вимкнено; set 99 → error', q == ['ok', 'error', 'error'] and not m.level('PB0'), q); q = ask(m, 'set 25'); m.run(ms=50)
    k, t = len(lines(m)), m.t; m.analog('PA0', 3.3); m.run(ms=1100); f = m.freq('PA5', t + .1); r.need('обрив датчика: нагрівач вимкнено за 100 мс', not level_at(m, 'PB0', t + .1) and not m.level('PB0')); r.need('LD2 блимає 5 Гц, одне повідомлення sensor fault', abs(f - 5) < .1 and lines(m)[k:] == ['sensor fault'], f'{f:.2f} Гц, {lines(m)[k:]}')
    m.analog('PA0', .20); m.run(ms=300); t = m.t; m.run(ms=300); r.need('датчик відновлено → робота триває', m.level('PB0') and not m.level('PA5') and not pulses(m, 'PA5', t)); return r.finish()

def check_6(r):
    """Секундомір."""
    val = lambda q: number(' '.join(q), r'^t=(\d+\.\d{3})$'); near = lambda x, y, d=.004: x is not None and abs(x - y) <= d
    m = r.board(); m.run(ms=30); q = ask(m, 'get'); r.need('спочатку t=0.000, LD2 не світиться', q == ['t=0.000'] and not m.level('PA5'), q)
    q = ask(m, 'start'); t0 = m.t - .030 + .0005; m.run(ms=1204); r.need('start → ok, LD2 світиться', q == ['ok'] and m.level('PA5'), q)
    e = m.t - t0; q = ask(m, 'lap'); r.need('lap → поточний час, лік триває', near(val(q), e) and m.level('PA5'), f'{q}, очікували {e:.3f}'); m.run(ms=700); e = m.t - t0; q = ask(m, 'stop'); r.need('stop → підсумок, LD2 гасне', near(val(q), e) and not m.level('PA5'), f'{q}, очікували {e:.3f}')
    m.run(ms=500); q2 = ask(m, 'get'); r.need('після stop час не змінюється', q == q2, q2); ask(m, 'start'); m.run(ms=1000); e2 = 1.030; q = ask(m, 'stop'); r.need('повторний start продовжує лік', near(val(q), e + e2, .006), f'{q}, очікували {e + e2:.3f}')
    q = ask(m, 'reset') + ask(m, 'get') + ask(m, 'strat'); r.need('reset → ok, t=0.000; невідома команда → error', q == ['ok', 't=0.000', 'error'], q)
    t = m.t; b1(m, t + .05); b1(m, t + .8); m.run(ms=1000); q = ask(m, 'get'); r.need('B1 запускає й зупиняє (одне натискання — одна дія)', near(val(q), .75, .01) and not m.level('PA5') and len(pulses(m, 'PA5', t)) == 1, f'{q}, очікували 0.750'); return r.finish()

def check_7(r):
    """Паркувальний таймер: одне натискання = 2 с."""
    left = lambda q: number(' '.join(q), r'^left=(\d+\.\d) s$'); m = r.board(); m.run(ms=50); r.need('спочатку не сплачено: PB0 = 1, LD2 = 0', m.level('PB0') and not m.level('PA5')); t = m.t; b1(m, t + .05); m.run(ms=350); q = ask(m, 'left')
    r.need('натискання додає 2 с: LD2 = 1, PB0 = 0', m.level('PA5') and not m.level('PB0')); x = left(q); e = t + 2.05 - (m.t - .03); r.need('left → залишок ±0,1 с', x is not None and abs(x - e) <= .101, f'{q}, очікували {e:.2f}')
    b1(m, m.t + .02); m.run(ms=(t + 4.6 - m.t)*1e3); off = next((a for a, v in m.trace('PB0') if v and a > t + .1), None); r.need('два натискання дають 4 с', off is not None and abs(off - t - 4.05) < .03, f'{off - t - .05:.2f} с' if off else 'час не вийшов'); r.need('одне повідомлення expired', lines(m).count('expired') == 1, lines(m))
    n = [a for a, v in m.trace('PA5') if v and t + 3.02 < a < t + 4.04]; r.need('останню секунду LD2 блимає 5 Гц, раніше — світиться сталим', 4 <= len(n) <= 6 and not [a for a, v in m.trace('PA5') if t + .1 < a < t + 3.0] and not m.level('PA5'), f'спалахів {len(n)}')
    for i in range(8): b1(m, m.t + .02 + .2*i, .06)
    m.run(ms=1600); q = ask(m, 'left'); x = left(q); r.need('не більше ніж 10 с', x is not None and 9.3 <= x <= 10, q); r.need('невідома команда → error', ask(m, 'lift') == ['error']); return r.finish()

CHECKS = {1: check_1, 2: check_2, 3: check_3, 4: check_4, 5: check_5, 6: check_6, 7: check_7}
'''

nb = Lab('5')
nb.header(['Скласти технічне завдання та приймальні випробування маленького пристрою до написання коду',
           'Отримати прошивку за допомогою помічника на вибір або написати її самостійно',
           'Перевірити код на всіх етапах: компілятор, статичний аналіз, емулятор, плата',
           'Вести протокол знайдених помилок і виправити їх',
           'Прочитати остаточний код рядок за рядком і захистити його'])
nb.toc([(0, 'Короткі теоретичні відомості', 'theory'),
        (0, 'Обладнання та схема', 'wiring'),
        (0, 'Порядок виконання', 'steps'),
        (0, 'Розв\'язаний приклад: S-метр', 'example'),
        (1, 'Крок 1. Технічне завдання', 'ex-spec'),
        (1, 'Крок 2. Приймальні випробування', 'ex-tests'),
        (1, 'Крок 3. Запит', 'ex-prompt'),
        (1, 'Крок 4. Чернетка та перевірка', 'ex-draft'),
        (1, 'Крок 5. Протокол помилок', 'ex-protocol'),
        (1, 'Крок 6. Рецензія та остаточна версія', 'ex-review'),
        (0, 'Індивідуальні завдання', 'variants'),
        (0, 'Ваша робота', 'work'),
        (1, '1. Уточнене завдання і власні випробування', 'my-tests'),
        (1, '2. Запит до помічника', 'my-prompt'),
        (1, '3. Прошивка', 'my-code'),
        (1, '4. Автоматична перевірка', 'my-check'),
        (1, '5. Протокол', 'my-protocol'),
        (1, '6. Випробування на платі', 'my-board'),
        (0, 'Оцінювання', 'rubric'),
        (0, 'Зміст звіту', 'report'),
        (0, 'Контрольні питання', 'control'),
        (0, 'Висновки', 'conclusions'),
        (0, 'Література', 'references')])

nb.md(r'''
**Як виконувати роботу.** Опрацюйте Лекції 14 і 15, розберіть приклад S-метра, установіть номер варіанта в комірці `VARIANT = …` і пройдіть кроки розділу «Ваша робота». Платний сервіс **не потрібен**: підійде будь-який безкоштовний чат, локальна модель або власноруч написаний код. Оцінюють не те, хто написав перший варіант, а те, як ви його перевірили й чи розумієте його.

---

## Короткі теоретичні відомості <a class="anchor" id="theory"></a>

Помічник породжує *правдоподібний* код (Лекція 15). Щоб перетворити правдоподібний код на правильний, потрібні три речі:

1. **Технічне завдання** — перелік вимог, кожну з яких можна виміряти. «Швидко реагує» — не вимога, «реагує не пізніше ніж через 20 мс» — вимога.
2. **Приймальне випробування** — сценарій для кожної вимоги: що подати на входи, коли, що виміряти, який допуск. Випробування складають **до** коду, інакше вони мимоволі повторять його помилки.
3. **Цикл перевірки** — компілятор → `cppcheck` → емулятор → плата. Кожну знайдену помилку записують, виправляють і перевірку повторюють **від початку**.

Доброю звичкою є перевіряти й самі випробування: вони мають не проходити на порожній заготовці та на навмисно зіпсованому коді.

**Числа, що знадобляться.** `HAL_Delay(N)` чекає від $N$ до $N+1$ мс, оскільки HAL додає один тік. Дільник таймера: $f = f_{TIM}/\big((PSC+1)(ARR+1)\big)$, $f_{TIM} = 170$ МГц. Код 12-бітового АЦП: $U = 3{,}3\cdot N/4096$ В. Період ударів метронома чи тривалість крапки в мілісекундах рідко бувають цілими, тому моменти подій рахують від початку відліку ($t_k = \lfloor k\cdot60000/n\rfloor$), а не додаванням округленого періоду.

---

## Обладнання та схема <a class="anchor" id="wiring"></a>

- плата NUCLEO-G431RB, кабель USB; програма-термінал (115200, 8N1);
- світлодіоди з резисторами 330 Ом на PB0, PB1, PB2, PB10 (кількість — за варіантом); LD2 (PA5) і кнопка B1 (PC13) уже є на платі;
- кнопка S2 між PB4 та GND (варіант 3), внутрішня підтяжка до живлення;
- потенціометр 10 кОм між 3,3 В і GND, повзунок до PA0 (приклад, варіант 5).
''')
nb.setup('import re\nfrom stm32.build import BuildError\nfrom stm32.nb import _strip')
nb.code(r'''
with schemdraw.Drawing(fontsize=11, unit=2) as d:
    d.add(elm.Rect(corner1=(0, 0), corner2=(3.4, 7.2)).at((0, 0))); d.add(elm.Label().at((1.7, 3.5)).label('NUCLEO-\nG431RB', fontsize=13))
    for i, p in enumerate(('PB0', 'PB1', 'PB2', 'PB10')):
        y = 6.6 - 1.15*i; d.add(elm.Label().at((2.95, y - .13)).label(p, fontsize=10)); d.add(elm.Resistor().endpoints((3.4, y), (6.2, y)).label('330' if i else '330 Ом', fontsize=10)); d.add(elm.LED().endpoints((6.2, y), (8.4, y))); d.add(elm.Label().at((8.6, y + .12)).label(f'HL{i + 1}', fontsize=10)); d.add(elm.Line().endpoints((8.4, y), (9.2, y)))
        if i: d.add(elm.Dot().at((9.2, y)))
    d.add(elm.Line().endpoints((9.2, 6.6), (9.2, .9))); d.add(elm.Ground().at((9.2, .9)))
    d.add(elm.Label().at((2.95, .77)).label('PB4', fontsize=10)); d.add(elm.Button().endpoints((3.4, .9), (6.4, .9)).label('S2 (вар. 3)', fontsize=10, loc='bottom')); d.add(elm.Line().endpoints((6.4, .9), (9.2, .9))); d.add(elm.Dot().at((9.2, .9)))
    d.add(elm.Label().at((.45, 3.47)).label('PA0', fontsize=10)); pot = d.add(elm.Potentiometer().endpoints((-3.2, 5.6), (-3.2, 1.6)).label('RP1\n10 кОм', fontsize=10, loc='top' )); d.add(elm.Line().endpoints(tuple(pot.tap), (tuple(pot.tap)[0], 3.6))); d.add(elm.Line().endpoints((tuple(pot.tap)[0], 3.6), (0, 3.6)))
    d.add(elm.Vdd().at((-3.2, 5.6)).label('3,3 В')); d.add(elm.Ground().at((-3.2, 1.6)))
''')
nb.md(r'''
Перед під'єднанням потенціометра перевірте, що крайні виводи йдуть до **3,3 В** (не 5 В) і GND: вхід АЦП у аналоговому режимі не розрахований на напругу, вищу за живлення.

---

## Порядок виконання <a class="anchor" id="steps"></a>

1. Розберіть приклад S-метра.
2. Виберіть варіант, перепишіть вимоги своїми словами, знайдіть неоднозначності.
3. Напишіть щонайменше два **власні** випробування й переконайтеся, що заготовка їх не проходить.
4. Складіть запит і отримайте чернетку (або напишіть її самі).
5. Проженіть чернетку через перевірку, запишіть кожну помилку в протокол, виправляйте по одній.
6. Прочитайте остаточний код рядок за рядком, позначте в коментарях неочевидні місця.
7. Навмисно зіпсуйте код у двох місцях і переконайтеся, що перевірка це помічає.
8. Прошийте плату, зніміть вимірювання, оформіть звіт.
''')

# ================================================================= приклад
nb.md(r'''
---

## Розв'язаний приклад: S-метр <a class="anchor" id="example"></a>

Приймачі показують силу сигналу стовпчиком (S-метр). Напругу автоматичного регулювання підсилення 0…3,3 В подано на PA0, показують її чотири світлодіоди. Пристрій не збігається з жодним варіантом, але проходить усі ті самі кроки.

### Крок 1. Технічне завдання <a class="anchor" id="ex-spec"></a>

| № | Вимога | Як вимірюємо |
|---|---|---|
| 1 | Рівень 1, 2, 3, 4 вмикається за напруги 0,5; 1,0; 1,5; 2,0 В; світиться стовпчик PB0, PB1, PB2, PB10 | сходинки напруги, рівні виводів |
| 2 | Шум ±20 мВ поблизу порога не спричиняє блимання рівня (гістерезис 50 мВ) | 4 запити `get` поспіль дають однаковий рівень |
| 3 | Після спаду сигналу найвищий світлодіод світиться ще 300 мс (±5 мс) | тривалість на PB10 |
| 4 | Реакція на зміну сигналу — до 20 мс, **зокрема під час утримання піка** | затримка фронту PB1 |
| 5 | UART 115200: `get` → `level=N peak=M`, інше → `error` | відповідь терміналу |
| 6 | Без попереджень GCC, без звернень до периферії без тактування | журнал збирання, емулятор |

Зверніть увагу на вимогу 4: уточнення «зокрема під час утримання» з'явилося, коли ми запитали себе, що станеться, якщо сигнал знову зросте. Саме такі уточнення ловлять помилки.

### Крок 2. Приймальні випробування <a class="anchor" id="ex-tests"></a>

Функція отримує об'єкт `r`. `r.board()` створює нову плату з вашою прошивкою, `r.need(вимога, умова, подробиця)` записує результат. У наступній комірці — допоміжні функції та випробування для всіх варіантів, у ще одній — випробування S-метра.
''')
nb.code(CHECKS_PY)
nb.code(r'''
def check_meter(r):
    """S-метр: випробування за вимогами 1–6."""
    leds = ('PB0', 'PB1', 'PB2', 'PB10'); bar = lambda m, t: ''.join(str(level_at(m, p, t)) for p in leds)
    m = r.board(); u = (.40, .70, 1.20, 1.70, 2.30)                                     # 1: сходинки по 50 мс
    m.analog('PA0', lambda t: u[min(int(t/.05), 4)]); m.run(ms=250)
    got = [bar(m, .05*i + .045) for i in range(5)]; r.need('1. пороги 0,5; 1,0; 1,5; 2,0 В', got == ['0000', '1000', '1100', '1110', '1111'], ' '.join(got))

    m = r.board(); m.analog('PA0', lambda t: 1.0 + .02*math.sin(2*math.pi*37*t)); m.run(ms=20)      # 2: шум біля порога
    q = [number(' '.join(ask(m, 'get', 11)), r'level=(\d)') for _ in range(4)]; r.need('2. шум ±20 мВ не змінює рівня', None not in q and len(set(q)) == 1, q)

    m = r.board(); m.analog('PA0', lambda t: 2.3 if t < .05 else .7 if t < .15 else 1.2); m.run(ms=370)      # 3 і 4: спад, потім зростання
    p = pulses(m, 'PB10'); hold = p[0][0] + p[0][1] - .05 if p else 0; r.need('3. утримання піка 300 ± 5 мс', abs(hold - .3) <= .005, ms(hold))
    on = next((t for t, v in m.trace('PB1') if v and t > .1), None); r.need('4. реакція до 20 мс під час утримання', on is not None and on - .15 <= .02, ms(on - .15) if on else 'немає')

    m = r.board(); m.analog('PA0', 1.7); m.run(ms=20); a = ask(m, 'get') + ask(m, 'gett', 10) + ask(m, 'GET', 10)
    r.need('5. команди UART', a == ['level=3 peak=3', 'error', 'error'], a); return r.finish()
''')
nb.md(r'''
Перевіряємо саме випробування: на порожній заготовці воно **має не пройти**.
''')
nb.c('stub', r'''
#include "course.h"
int main(void) { HAL_Init(); clock_170mhz(); while (1) __WFI(); }
''', 'hal')
nb.code("r = check_meter(Report(fw['stub'])); print('порожня заготовка пройшла?', r.ok()); r.show()", hidden=False)
nb.md(r'''
### Крок 3. Запит <a class="anchor" id="ex-prompt"></a>

> МК STM32G431RB (NUCLEO-G431RB), SYSCLK = PCLK1 = PCLK2 = 170 МГц, налаштовано функцією `clock_170mhz()`; `console_init(115200)` спрямовує `printf` в USART2 (PA2/PA3). GCC, C11, HAL, один файл `main.c`, підключено `course.h`.
> Вхід: PA0 = ADC1_IN1, 0…3,3 В. Виходи: PB0, PB1, PB2, PB10, активний рівень 1.
> *Поведінка:* вимоги 1–5 з таблиці (вставлено дослівно).
> *Обмеження:* без `HAL_Delay()` у головному циклі, без динамічної пам'яті; логіка рівня й піка — окрема функція без викликів HAL.
> *Приймання:* `-Wall -Wextra` без попереджень, випробування `check_meter()` (вставлено).
> Спершу перелічи припущення, потім дай повний файл.

### Крок 4. Чернетка та перевірка <a class="anchor" id="ex-draft"></a>

Чернетку нижче **складено для навчання**: у правильну програму внесено шість типових помилок, описаних у Лекції 15. Це не відповідь конкретної моделі. Спробуйте знайти помилки самі, перш ніж читати далі. Пам'ятайте, що код збудовано охайно й прокоментовано.
''')
FIXES = [
    ('стала з іншого сімейства', [('ADC_SAMPLETIME_480CYCLES', 'ADC_SAMPLETIME_247CYCLES_5')]),
    ('немає тактування порту B', [('static void leds_init(void)\n{\n    GPIO_InitTypeDef g = {0};\n', 'static void leds_init(void)\n{\n    GPIO_InitTypeDef g = {0};\n    __HAL_RCC_GPIOB_CLK_ENABLE();\n')]),
    ('блокувальне утримання піка', [('    if (m->level >= m->peak) { m->peak = m->level; m->peak_time = now; }\n', '    if (m->level >= m->peak) { m->peak = m->level; m->peak_time = now; }\n    else if (now - m->peak_time >= HOLD_MS) { m->peak = m->level; m->peak_time = now; }\n'),
                                   ('GPIO_PIN_SET : GPIO_PIN_RESET);\n            if (meter.level < meter.peak) { HAL_Delay(HOLD_MS); meter.peak = meter.level; }      /* утримати пік */\n', 'GPIO_PIN_SET : GPIO_PIN_RESET);\n')]),
    ('гістерезис оголошено, але не використано', [('mv < on_mv[m->level - 1]', 'mv + HYST_MV < on_mv[m->level - 1]')]),
    ('порівняння лише перших трьох літер', [('strncmp(line, "get", 3) == 0', 'strcmp(line, "get") == 0')]),
    ('немає volatile', [('static uint8_t len;\nstatic bool line_ready; ', 'static volatile uint8_t len;\nstatic volatile bool line_ready; ')]),
]
draft = MAIN_C
for _, pairs in reversed(FIXES):
    for bad, good in pairs: assert draft.count(good) == 1, (draft.count(good), good); draft = draft.replace(good, bad)
nb.code("DRAFT = r'''\n" + draft.rstrip('\n') + "\n'''", hidden=False)
nb.md(r'''
Функція `verify()` виконує етапи по черзі й зупиняється, якщо код не зібрався. Нею ж ви перевірятимете власну роботу.
''')
nb.code(r'''
def verify(code, check, show=True):
    """Етапи 1, 2 і 4 циклу перевірки. Повертає (зібрано без попереджень, зауваження cppcheck, протокол випробування або None)."""
    try: f = build(code, hal=True); log = _strip(f.log)
    except BuildError as e: f, log = None, _strip(str(e))
    msgs = [l for l in log.splitlines() if re.search(r'error|warning|undefined', l) and 'ld returned' not in l]; cpp = [l for l in cppcheck(code).splitlines() if re.search(r': (error|warning|performance|portability):', l)]
    if show:
        print('1. Компілятор: ' + ('✅ без попереджень' if not msgs else '⚠️\n   ' + '\n   '.join(m[:150] for m in msgs[:4]))); print('2. cppcheck:   ' + ('✅ помилок немає' if not cpp else '⚠️\n   ' + '\n   '.join(cpp[:4])))
        if f: s = f.size(); print(f"   Flash {s['flash']} Б, ОЗП {s['ram']} Б")
    r = check(Report(f)) if f else None
    if show and r: print('4. Емулятор:'); r.show()
    return not msgs, cpp, r

verify(DRAFT, check_meter);
''', hidden=False)
nb.md(r'''
Етап 3 (тест на комп'ютері) можливий, бо логіку відокремлено від HAL. Вирізаємо цю частину файла й перевіряємо властивість, яка не потребує ні АЦП, ні UART: дрібні коливання навколо порога не змінюють рівня.
''')
nb.code(r'''
LOGIC_TEST = r"""
#include <stdio.h>
int main(void)
{
    int bad = 0;
    for (int k = 0; k < LEVELS; k++) {                         /* шум ±20 мВ навколо кожного порога */
        Meter m = {0}; int changes = 0, prev = -1;
        for (uint32_t t = 0; t < 1000; t++) {
            meter_step(&m, (uint32_t)(on_mv[k] + (int)(t * 7 % 41) - 20), t);
            if (t > 50 && m.level != prev) changes++;
            prev = m.level;
        }
        if (changes) { bad++; printf("поріг %u мВ: рівень змінився %d разів\n", on_mv[k], changes); }
    }
    Meter m = {0};
    if (meter_led(&m, 0)) { bad++; printf("без сигналу світлодіод світиться\n"); }
    printf(bad ? "тест не пройдено\n" : "тест пройдено\n");
    return bad != 0;
}
"""
def logic_test(code):
    a, b = code.index('#define LEVELS'), code.index('/* ---------- драйвери')
    return host_test({'t.c': '#include <stdint.h>\n#include <stdbool.h>\n' + code[a:b] + LOGIC_TEST})
print(logic_test(DRAFT))
''', hidden=False)
nb.md(r'''
Тепер виправляємо **по одній** помилці й щоразу повторюємо всю перевірку. Список `FIXES` містить зроблені заміни: зліва було, справа стало.
''')
nb.code('FIXES = ' + '[\n' + ''.join(f'    ({name!r}, [\n' + ''.join(f'        ({bad!r},\n         {good!r}),\n' for bad, good in pairs) + '    ]),\n' for name, pairs in FIXES) + ''']

def score(code):
    clean, cpp, r = verify(code, check_meter, show=False)
    unit = '✅' if 'код завершення' not in logic_test(code) else '⚠️'
    failed = [n.split('.')[0] if n[0].isdigit() else '6' for n, ok, _ in r.rows if not ok] if r else None
    return f"{'✅' if clean else '⚠️':<11}{'✅' if not cpp else '⚠️':<10}{unit:<11}" + ('не зібрано' if r is None else '✅ усі вимоги' if not failed else 'не виконано вимоги ' + ', '.join(failed))

print(f"{'Версія':<56}{'компілятор':<12}{'cppcheck':<10}{'тест на ПК':<11}емулятор"); code = DRAFT
print(f"{'0. чернетка':<56}{score(code)}")
for k, (name, pairs) in enumerate(FIXES, 1):
    for bad, good in pairs: assert code.count(bad) == 1, bad; code = code.replace(bad, good)
    print(f"{f'{k}. виправлено: {name}':<56}{score(code)}")
FINAL = code
''', hidden=False)
nb.md(r'''
Після п'ятого виправлення всі випробування зелені, хоча в коді лишилася ще одна помилка. Її знайшла тільки **рецензія**.

### Крок 5. Протокол помилок <a class="anchor" id="ex-protocol"></a>

| № | Де виявлено | Ознака (дослівно або число) | Причина | Виправлення | Урок |
|---|---|---|---|---|---|
| 1 | компілятор | `'ADC_SAMPLETIME_480CYCLES' undeclared` | стала з HAL для STM32F4; у G4 тривалості вибірки інші | `ADC_SAMPLETIME_247CYCLES_5` | указувати сімейство й перевіряти сталі за заголовним файлом |
| 2 | емулятор | `GPIOB: звернення без увімкненого тактування`, світлодіоди не світяться | забуто `__HAL_RCC_GPIOB_CLK_ENABLE()` | додано в `leds_init()` | компілятор цього не бачить |
| 3 | емулятор, вимога 4 | під час утримання піка пристрій не реагує на зміну сигналу | `HAL_Delay(300)` у головному циклі, хоча запит це забороняв | позначка часу `peak_time` | обмеження із запиту теж треба перевіряти |
| 4 | тест на ПК та емулятор, вимога 2 | рівень змінюється між сусідніми запитами `get` | `HYST_MV` оголошено, але не використано | `mv + HYST_MV < on_mv[…]` | наявність сталої чи коментаря не доводить, що вона працює |
| 5 | емулятор, вимога 5 | `gett` → `level=3 peak=3` замість `error` | `strncmp(…, 3)` порівнює лише початок | `strcmp()` | випробовувати й неправильні команди |
| 6 | рецензія | випробування пройдено | прапорець і довжину рядка змінює переривання, а `volatile` немає; працювало завдяки викликам HAL у циклі | додано `volatile` | зелений тест не замінює читання |

Про останній рядок варто сказати більше. Функції HAL компілятор бачить як зовнішні й тому змушений перечитувати змінні після їхнього виклику. Варто комусь спростити цикл, перейти на регістри чи ввімкнути оптимізацію під час компонування — і програма може зависнути без видимої причини.

### Крок 6. Рецензія та остаточна версія <a class="anchor" id="ex-review"></a>

Остаточний код збігається з файлом `firmware/labs/lab5/main.c`, який збирають для плати.
''')
nb.code(r'''
with open('firmware/labs/lab5/main.c', encoding='utf-8') as fh: MAIN = fh.read()
print('збігається з firmware/labs/lab5/main.c:', FINAL.strip() == MAIN.strip()); verify(MAIN, check_meter); print('3. Тест на ПК:', logic_test(MAIN))
fw['meter'] = build(MAIN, hal=True); m = Board(fw['meter']); m.analog('PA0', lambda t: max(2.4*math.sin(2*math.pi*1.2*t), 0)*(1 if t < .8 else .55) + .1); m.run(ms=1800)
scope(m, ['PB10', 'PB2', 'PB1', 'PB0'], analog=['PA0'], names={'PA0': 'Сигнал PA0'}, title='S-метр: стовпчик і утримання піка'); plt.show()
''', hidden=False)
nb.md(r'''
**Приклад захисту.** На захисті викладач вибирає кілька рядків і запитує «чому саме так?». Відповіді для нашого коду:

- *Чому `now - m->peak_time >= HOLD_MS`, а не порівняння з сумою?* Різниця беззнакових чисел правильна й після переповнення лічильника (Лекція 14).
- *Чому в `meter_step()` цикли `while`, а не `if`?* Сигнал може стрибнути через кілька порогів за одну мілісекунду; `if` піднімав би рівень по одному.
- *Навіщо `if (!line_ready)` в обробнику?* Поки головний цикл читає рядок, обробник не повинен його змінювати. Плата за простоту: символи, що надійшли в цей час, втрачаються.
- *Навіщо `adc_mv()` повертає результат попереднього перетворення?* За мілісекунду воно давно завершилося, тому процесор не чекає. Ціна — запізнення на 1 мс, що вкладається в дозволені 20 мс.
- *Чому час вибірки 247,5 такту?* Швидкість тут не потрібна, а довша вибірка допускає більший опір джерела сигналу (Лекція 12).
- *Що зламається, якщо прибрати `HAL_ADCEx_Calibration_Start()`?* В емуляторі — нічого, а на платі з'явиться зміщення нуля. Це приклад помилки, яку видно лише на етапі 5.
''')

# ================================================================= варіанти
SPECS = {
 1: ('Тренажер реакції', '''Кнопка B1, світлодіод LD2, UART.
1. Перше натискання B1 починає раунд. Через випадкову паузу 1–3 с засвічується LD2; паузи різних раундів різні.
2. Гравець натискає B1. Прошивка гасить LD2 і надсилає `time=NNN ms` — час від увімкнення LD2 до першого торкання контактів, похибка до ±10 мс.
3. Натискання раніше за LD2: `false start`, раунд завершено, LD2 не засвічується.
4. Немає натискання протягом 1000 мс: LD2 гасне, `too slow`.
5. Наступне натискання після завершення починає новий раунд.
Підказка: якщо фільтр брязкоту підтверджує натискання через 20 мс, ці 20 мс слід відняти.'''),
 2: ('Метроном', '''Кнопка B1, LD2, світлодіод PB0, UART.
1. Після запуску мовчить. B1 запускає й зупиняє; після зупинки LD2 і PB0 погашені.
2. Кожен удар — імпульс LD2 50 мс (±3 мс). Типовий темп 120 ударів за хвилину.
3. Кожен четвертий удар, починаючи з першого, — акцент: одночасно з LD2 світиться PB0.
4. `bpm N`, N = 40…240 → `ok`, темп змінюється під час роботи; інакше `error`, темп не змінюється.
5. Похибка не накопичується: середній період відрізняється від 60/N не більше ніж на 0,05 %.'''),
 3: ('Кодовий замок', '''Кнопка B1 вводить «1», кнопка S2 (PB4) — «2»; світлодіод PB0 зображає електрозамок; UART.
1. Код 1-2-2-1: PB0 вмикається на 1 с (±20 мс), повідомлення `open`.
2. Після чотирьох неправильних символів — `wrong`, замок зачинено, введення починається спочатку.
3. Пауза понад 2 с між натисканнями скидає введене (без повідомлення).
4. Три помилки поспіль: після `wrong` ще й `blocked`; 5 с натискання ігноруються без повідомлень.
5. Правильний код обнуляє лічильник помилок. Брязкіт не створює зайвих символів.'''),
 4: ('Маяк Морзе', '''Кнопка B1, LD2 (замість передавача), UART.
1. Натискання B1 передає позивний один раз. Типовий позивний `TEST`, тривалість крапки 100 мс.
2. Тире — 3 одиниці, пауза між елементами — 1, між літерами — 3 одиниці; точність кожного елемента ±3 мс.
3. `call XXXX` — новий позивний: 1–15 великих латинських літер і цифр → `ok`.
4. `wpm N`, N = 5…25 слів за хвилину → `ok`; одиниця дорівнює 1200/N мс.
5. Неправильна команда → `error`, налаштування не змінюються. Натискання під час передавання ігнорується.'''),
 5: ('Термостат', '''Датчик на PA0: 10 мВ/°C (25 °C = 250 мВ); нагрівач — світлодіод PB0; LD2 — аварія; UART.
1. Уставка типово 25 °C. Нагрівач вмикається нижче ніж уставка − 1 °C, вимикається вище ніж уставка + 1 °C, між ними зберігає стан.
2. Шум у кілька мілівольтів не спричиняє зайвих перемикань.
3. `get` → `T=24.9 heater=1` (один десятковий знак; нагрівач 0 або 1).
4. `set N`, N = 5…40 → `ok`; інакше `error`, уставка не змінюється.
5. Напруга понад 1 В — обрив датчика: не пізніше ніж через 100 мс нагрівач вимкнено, одне повідомлення `sensor fault`, LD2 блимає 5 Гц. Коли датчик відновлено, LD2 гасне, робота триває.'''),
 6: ('Секундомір', '''Кнопка B1, LD2 (світиться, поки йде лік), UART.
1. `start` → `ok`, `stop` → `t=S.mmm` (секунди й рівно три знаки мілісекунд).
2. `lap` і `get` → поточний час у тому самому форматі, лік не переривається.
3. Повторний `start` продовжує лік від збереженого значення; `reset` → `ok`, лік зупинено, час 0.000.
4. B1 запускає та зупиняє лік (без повідомлень), одне натискання — одна дія.
5. Невідома команда → `error`. Похибка — до 4 мс відносно моменту отримання команди.'''),
 7: ('Паркувальний таймер', '''Кнопка B1 («монета»), LD2 — оплачено, PB0 — не оплачено, UART. Час стиснуто: 1 монета = 2 с.
1. Після запуску час не оплачено: PB0 світиться, LD2 — ні.
2. Кожне натискання додає 2 с до залишку, загалом не більше ніж 10 с. Поки час оплачено, LD2 світиться, PB0 погашено.
3. Останню секунду LD2 блимає 5 Гц.
4. Коли час вийшов: LD2 гасне, PB0 світиться, одне повідомлення `expired`.
5. `left` → `left=N.N s` (один десятковий знак); інша команда → `error`.'''),
}
def spec_md(k):
    name, t = SPECS[k]; out = []
    for l in t.split('\n'): out.append(('\n' if l[:2] == '1.' or l.startswith('Підказка') else '') + l)
    return f'### Варіант {k}. {name}\n\n' + '\n'.join(out)
nb.md(r'''
---

## Індивідуальні завдання <a class="anchor" id="variants"></a>

Спільні умови: NUCLEO-G431RB, 170 МГц, HAL, один файл `main.c`. Команди UART надходять рядком із `\r` або `\n` у кінці, 115200 8N1; відповідь закінчується `\r\n`; великі й малі літери розрізняються. Кнопки брязкотять до 5 мс, кожне натискання спрацьовує один раз. Жодна справа не блокує інші. Прошивка надсилає **лише** перелічені повідомлення: привітання після запуску не потрібне.

''' + '\n\n'.join(spec_md(k) for k in SPECS))
nb.code('SPECS = {\n' + ''.join(f'    {k}: ({a!r}, {b!r}),\n' for k, (a, b) in SPECS.items()) + '}', hidden=True)

nb.md(r'''
---

## Ваша робота <a class="anchor" id="work"></a>
''')
nb.code(r'''
VARIANT = 1        # <-- номер вашого варіанта (1..7)

print(f'Варіант {VARIANT}. {SPECS[VARIANT][0]}\n\n{SPECS[VARIANT][1]}')
''', hidden=False)
nb.md(r'''
### 1. Уточнене завдання і власні випробування <a class="anchor" id="my-tests"></a>

Заповніть таблицю вимог на зразок прикладу. Знайдіть щонайменше одну неоднозначність і запишіть, як ви її розв'язали (наприклад: «що робить метроном, якщо темп змінено посередині такту?»).

| № | Вимога | Як вимірюємо | Допуск |
|---|---|---|---|
| 1 | *…* | *…* | *…* |

Потім напишіть щонайменше **два** випробування, яких немає в готовій перевірці: крайній випадок, незвичний порядок дій, довга робота. Шаблон нижче вже виконується; замініть його вміст.
''')
nb.code(r'''
def my_tests(r):
    m = r.board()                               # нова плата з вашою прошивкою
    m.press(0.10, 0.08, bounce=4)               # B1 о 100 мс на 80 мс, з брязкотом
    m.uart_send('hello\r', t=0.30)              # команда від комп'ютера
    m.run(ms=500)
    r.need('невідома команда → error', 'error' in lines(m), lines(m))       # <-- ваша вимога, умова, подробиця
    # корисне: pulses(m, 'PA5'), m.trace('PB0'), m.freq('PA5'), level_at(m, 'PB0', 0.2), ask(m, 'get')
    return r

print('Заготовка не повинна проходити ваші випробування:'); my_tests(Report(fw['stub'])).show()
''', hidden=False)
nb.md(r'''
### 2. Запит до помічника <a class="anchor" id="my-prompt"></a>

Комірка складає основу запиту з вашого варіанта. Доповніть її уточненнями з пункту 1. Якщо пишете код самостійно, збережіть цей текст як технічне завдання: він потрібен і вам.
''')
nb.code(r'''
MY_NOTES = """
- (ваші уточнення вимог)
"""
print(f"""МК STM32G431RB, плата NUCLEO-G431RB. SYSCLK = PCLK1 = PCLK2 = 170 МГц: clock_170mhz() уже написано.
console_init(115200) налаштовує USART2 (PA2/PA3) і printf; глобальна змінна huart2.
GCC, C11, бібліотека HAL, один файл main.c, #include "course.h". SysTick — тік HAL 1 мс.
Виводи: LD2 = PA5 (активна 1); B1 = PC13 (натиснута = 1, підтяжка на платі); S2 = PB4 (натиснута = 0, внутрішня підтяжка);
світлодіоди PB0, PB1, PB2, PB10 (активна 1); аналоговий вхід PA0 = ADC1_IN1.

Пристрій: {SPECS[VARIANT][0]}
{SPECS[VARIANT][1]}

Уточнення:{MY_NOTES}
Команди UART закінчуються \\r або \\n, відповіді — \\r\\n; інших повідомлень немає. Брязкіт кнопок до 5 мс.
Обмеження: без HAL_Delay() у головному циклі, без malloc; змінні, спільні з перериваннями, — volatile; без попереджень з -Wall -Wextra.
Спершу перелічи припущення, потім дай повний файл main.c. Якщо даних бракує — запитай.""")
''', hidden=False)
nb.md(r'''
### 3. Прошивка <a class="anchor" id="my-code"></a>

Вставте чернетку в комірку замість заготовки. Не виправляйте помилок «на льоту»: спершу запустіть перевірку й запишіть, що вона показала.
''')
nb.c('my', r'''
#include "course.h"

int main(void)
{
    HAL_Init(); clock_170mhz(); console_init(115200);
    /* TODO: ваша прошивка */
    while (1) {
        __WFI();
    }
}
''', 'hal')
nb.md(r'''
### 4. Автоматична перевірка <a class="anchor" id="my-check"></a>

Спершу — готові випробування варіанта, потім ваші. Для складніших варіантів перевірка може тривати до хвилини.
''')
nb.code(r'''
verify(src['my'], CHECKS[VARIANT])
print('\nВласні випробування:'); my_tests(Report(fw['my'])).show()
''', hidden=False)
nb.md(r'''
Щоб побачити, **чому** вимога не виконана, відтворіть сценарій вручну й подивіться осцилограму:
''')
nb.code(r'''
m = Board(fw['my']); m.press(0.05, 0.08, bounce=3); m.uart_send('get\r', t=0.2); m.run(ms=400)
scope(m, ['PC13', 'PA5', 'PB0'], names={'PC13': 'B1', 'PA5': 'LD2'}, title='Мій сценарій'); plt.show()
print('UART:', lines(m) or 'нічого', '| зауваження емулятора:', [w for _, w in m.warnings + m.log] or 'немає')
''', hidden=False)
nb.md(r'''
**Перевірка перевірки.** Коли все стане зеленим, навмисно зіпсуйте свій код двома способами (наприклад, змініть межу часу й приберіть захист від брязкоту) та запустіть перевірку знову. Обидва дефекти мають бути знайдені. Якщо ні — допишіть випробування в `my_tests()`.

### 5. Протокол <a class="anchor" id="my-protocol"></a>

| № | Етап | Ознака (дослівне повідомлення або число) | Причина | Виправлення | Хто знайшов причину (ви чи помічник) |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |

Якщо чернетка запрацювала з першого разу, протокол усе одно не порожній: запишіть, які твердження в коді ви перевірили та як (номери AF, дільники, сталі HAL), і результати двох навмисних дефектів. **Вигадувати помилки не можна.**

Декларація про використання ШІ:

- інструмент і вид використання (чат, редактор, агент) або «не використовувався»: …
- що зробив інструмент: …
- що зроблено самостійно: …
- як перевірено: …

### 6. Випробування на платі <a class="anchor" id="my-board"></a>

1. Скопіюйте код у теку `firmware/labs/lab5_my/main.c` (файл прикладу не змінюйте).
2. Зберіть і прошийте:

```bash
cd firmware
./run_app.sh labs/lab5_my          # лише зібрати
./run_app.sh labs/lab5_my flash    # зібрати й записати через ST-Link
./run_terminal.sh                  # термінал COM-порту
```

3. Повторіть приймальні випробування вручну. Осцилографом або логічним аналізатором виміряйте одну часову величину вашого варіанта (імпульс 50 мс, відчинення 1 с, крапку, частоту блимання) і порівняйте з вимогою та з емулятором.
4. Запишіть, що на платі виявилося інакшим, ніж у моделі.
''')
nb.md(r'''
---

## Оцінювання <a class="anchor" id="rubric"></a>

| Критерій | Бали | На найвищий бал | Половина балів |
|---|---|---|---|
| Технічне завдання | 15 | усі вимоги вимірювані, знайдено й розв'язано неоднозначність | вимоги переписано без допусків |
| Власні випробування | 20 | два і більше змістовних; доведено, що вони ловлять навмисні дефекти | випробування є, але жодного разу не падали |
| Протокол перевірки | 25 | дослівні ознаки, справжні причини, кожну помилку виправлено окремо | «не працювало, помічник виправив» |
| Прошивка | 15 | усі вимоги, без попереджень, читабельна | частина вимог або блокувальний код |
| Плата | 5 | виміряно часову величину, пояснено відмінність від моделі | лише «працює» |
| Захист коду | 20 | пояснено будь-який рядок, невелику зміну внесено на місці без помічника | пояснено загальну ідею |

- Використання ШІ **не** знижує оцінки, відмова від нього — теж. Код, написаний самостійно, оцінюють за тими самими критеріями.
- Прошивка, яка працює, без протоколу й захисту — не більше ніж 20 балів.
- Приховане використання ШІ, вигадані вимірювання чи помилки — робота не зараховується.
- Чесно описана невиконана вимога з правильним поясненням причини коштує лише балів за цю вимогу.

---

## Зміст звіту <a class="anchor" id="report"></a>

1. Титульний аркуш, мета, варіант.
2. Таблиця вимог з допусками й розв'язана неоднозначність.
3. Схема з'єднань свого варіанта.
4. Остаточний запит (або технічне завдання) і власні випробування з поясненням, що вони перевіряють.
5. Протокол помилок і декларація про використання ШІ.
6. Остаточний код з коментарями та вивід комірки перевірки.
7. Результати двох навмисних дефектів.
8. Осцилограма з плати, порівняння «вимога — емулятор — плата».
9. Висновки: які помилки знайшов кожен етап, що ви змінили б у своєму запиті.

---

## Контрольні питання <a class="anchor" id="control"></a>

1. Чому випробування пишуть до коду, а не після?
2. Наведіть приклад помилки з цієї роботи, яку не може знайти компілятор. Який етап її знаходить і чому?
3. Чому після виправлення однієї помилки повторюють усю перевірку, а не лише випробування, що не пройшло?
4. У прикладі відсутність `volatile` не виявив жоден тест. Чому? За яких змін вона проявилася б?
5. Чим небезпечна згенерована стала з назвою `HYST_MV`, яку ніде не використано?
6. Як перевірити номер альтернативної функції виводу, не покладаючись на помічника?
7. Помічник пропонує збільшити допуск у випробуванні, «щоб воно стало стабільним». За яких умов це правильно?
8. Чому додавання округленого періоду накопичує похибку, а обчислення $t_k$ від початку — ні? Оцініть похибку для 130 ударів за хвилину через 10 хвилин.
9. Що саме ви повідомите у звіті про використання ШІ і навіщо?
''')
nb.conclusions()
nb.md(r'''
---

## Література <a class="anchor" id="references"></a>

1. Лекція 14 «Архітектура прошивки: автомати, RTOS, надійність і тестування» і Лекція 15 «Штучний інтелект у розробленні програм для STM32» цього курсу.
2. STMicroelectronics. RM0440: STM32G4 series advanced Arm-based 32-bit MCUs. Reference manual.
3. STMicroelectronics. UM2570: Description of STM32G4 HAL and low-layer drivers. User manual.
4. STMicroelectronics. UM2505: STM32G4 Nucleo-64 boards (MB1367). User manual.
''')
nb.footer()
print(nb.save())

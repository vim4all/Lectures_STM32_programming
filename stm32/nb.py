"""Засоби для зошитів: комірка %%stm32 (збирання C-коду), осцилограми, карта пам'яті, поля регістрів."""
import os, re, shlex
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle
from .build import build, cc, host_test, sh, BuildError, Firmware, FW, ROOT
from .sim import Board, CHIP, SimError, VDD

fw = {}                                                    # зібрані прошивки: fw['назва']
src = {}                                                   # їхні тексти
CLR = ['#4f46e5', '#0d9488', '#ea580c', '#be185d', '#0369a1', '#65a30d', '#7c3aed', '#b45309']


_FORMS = {'байт': ('байт', 'байти', 'байтів'), 'такт': ('такт', 'такти', 'тактів'), 'рядок': ('рядок', 'рядки', 'рядків'),
          'символ': ('символ', 'символи', 'символів'), 'раз': ('раз', 'рази', 'разів')}


def noun(n, word):
    """Форма іменника після числа: 1 байт, 304 байти, 11 байтів."""
    n = abs(round(float(n))); one, few, many = _FORMS[word]
    if n % 100 in (11, 12, 13, 14): return many
    return one if n % 10 == 1 else few if n % 10 in (2, 3, 4) else many


def _strip(log): return re.sub(r'/tmp/\S*?/(?=[\w.]+)', '', log)


def stm32_magic(line, cell):
    """%%stm32 назва [hal] [-O0|-Os|…] [-DX=1] [size] — зібрати C-код комірки; результат у fw['назва'].

    hal — під'єднати HAL, clock_170mhz() і printf (course.h); fail — очікуємо помилку збирання; quiet — нічого не друкувати."""
    a = shlex.split(line); name, a = a[0], a[1:]
    opt = next((x for x in a if x.startswith('-O')), '-Os'); src[name] = cell
    try:
        f = build(cell, hal='hal' in a, opt=opt, defs=[x[2:] for x in a if x.startswith('-D')], extra=' '.join(x for x in a if x[:1] == '-' and x[:2] not in ('-O', '-D')))
    except BuildError as e:
        if 'fail' in a: print(_strip(str(e))); return
        raise BuildError(_strip(str(e))) from None
    if 'fail' in a: raise RuntimeError('очікувалася помилка збирання, але код зібрався')
    fw[name] = f
    if 'quiet' not in a:
        if f.log: print(_strip(f.log))
        s = f.size(); print(f"✅ {name}: Flash {s['flash']} байт ({s['flash'] / 131072:.1%} від 128 КБ), ОЗП {s['ram']} байт ({s['ram'] / 32768:.1%} від 32 КБ), {opt}")


def register():
    ip = get_ipython(); ip.register_magic_function(stm32_magic, 'cell', 'stm32')


# ---------------------------------------------------------------- осцилограми
def scope(mcu, pins, t0=None, t1=None, unit=None, title=None, names=None, irq=False, uart=None, analog=(), figsize=None, ax=None, marks=()):
    """Часові діаграми: pins — цифрові виводи, analog — виводи з напругою (вхід АЦП або вихід ЦАП), irq — доріжка обробників
    переривань, uart='USART2' — підписати байти на TX, marks — [(час, підпис), …]. Час t0, t1 — у секундах."""
    t0 = 0.0 if t0 is None else t0; t1 = mcu.t if t1 is None else t1
    unit = unit or ('с' if t1 - t0 >= 1 else 'мс' if t1 - t0 >= 1e-3 else 'мкс'); k = {'с': 1, 'мс': 1e3, 'мкс': 1e6, 'нс': 1e9}[unit]
    names = names or {}; rows = [('d', p) for p in pins] + [('a', p) for p in analog] + ([('i', '')] if irq else [])
    n = len(rows)
    if ax is None: _, ax = plt.subplots(figsize=figsize or (10, 0.75 * n + 1.1))
    yt, yl = [], []
    for j, (kind, p) in enumerate(rows):
        y = (n - 1 - j) * 1.4; c = CLR[j % len(CLR)]; yt.append(y + .5); yl.append(names.get(p, p) if kind != 'i' else 'Переривання')
        if kind == 'd':
            tr = mcu.trace(p); v = next((v for t, v in reversed(tr) if t <= t0), 0); T, V = [t0], [v]
            for t, v in tr:
                if t0 < t <= t1: T.append(t); V.append(v)
            T.append(t1); V.append(V[-1]); ax.step(np.array(T) * k, y + np.array(V), where='post', color=c, lw=1.8)
            ax.fill_between(np.array(T) * k, y, y + np.array(V), step='post', color=c, alpha=.12, lw=0)
            if uart and p in ('PA2', 'PA9', 'PC10', 'PB6', 'PB10'):
                for t, b, bits in mcu.uart_tx.get(uart, []):
                    d = 10 / mcu.p[uart].baud()
                    if t0 <= t and t + d <= t1 and d / (t1 - t0) > .02: ax.text((t + d / 2) * k, y + 1.06, repr(chr(b)) if 32 <= b < 127 else f'0x{b:02X}', ha='center', va='bottom', fontsize=9, color=c)
        elif kind == 'a':
            u = mcu.volt.get(p)
            if u is not None:
                T = np.linspace(t0, t1, 1500); U = np.array([u(t) if callable(u) else u for t in T]); ax.plot(T * k, y + U / VDD, color=c, lw=1.6)
            elif p in mcu.aout:
                o = [(t, v) for t, v in mcu.aout[p]]; v0 = next((v for t, v in reversed(o) if t <= t0), 0)
                T = [t0] + [t for t, _ in o if t0 < t <= t1] + [t1]; U = [v0] + [v for t, v in o if t0 < t <= t1]; ax.step(np.array(T) * k, y + np.array(U + U[-1:]) / VDD, where='post', color=c, lw=1.6)
            ax.text(1.005, y / 1 + 1, '3,3 В', transform=ax.get_yaxis_transform(), fontsize=8, va='center', color='#64748b'); ax.text(1.005, y, '0', transform=ax.get_yaxis_transform(), fontsize=8, va='center', color='#64748b')
        else:
            seen = {}
            for a, b, nm, lvl in mcu.exceptions:
                b = b or t1
                if b < t0 or a > t1: continue
                col = seen.setdefault(nm, CLR[(j + len(seen)) % len(CLR)]); h = .3 + .25 * min(lvl, 3)
                ax.add_patch(Rectangle((a * k, y), max(b - a, (t1 - t0) / 700) * k, h, color=col, alpha=.75, lw=0))
            for q, (nm, col) in enumerate(seen.items()): ax.plot([], [], color=col, lw=6, alpha=.75, label=nm)
            if seen: ax.legend(loc='upper center', bbox_to_anchor=(.5, -0.32 if n < 3 else -0.18), ncol=4, fontsize=9, frameon=False)
    for t, s in marks:
        ax.axvline(t * k, color='#dc2626', lw=1, ls='--'); ax.text(t * k, 1.01, s, fontsize=9, color='#dc2626', ha='center', va='bottom', transform=ax.get_xaxis_transform())
    ax.set_yticks(yt, yl); ax.set_ylim(-.25, n * 1.4 - .1 if not (uart and rows[0][1] in ('PA2', 'PA9')) else n * 1.4 + .15); ax.set_xlim(t0 * k, t1 * k); ax.set_xlabel(f'Час, {unit}'); ax.grid(axis='y', visible=False)
    if title: ax.set_title(title, pad=16 if marks else 8)
    return ax


# ---------------------------------------------------------------- пам'ять
def memory_map(f, title=None):
    """Розміщення секцій прошивки у Flash та ОЗП і вільне місце."""
    fig, axs = plt.subplots(2, 1, figsize=(10, 3.2)); heap = 0
    regs = (('Flash, 128 КБ', 0x08000000, 131072), ('ОЗП, 32 КБ', 0x20000000, 32768))
    for ax, (nm, base, size) in zip(axs, regs):
        x = 0
        items = [(n, a - base, s) for n, a, s, _ in f.sections if base <= a < base + size and n != '._user_heap_stack']
        if base == 0x08000000: items += [('.data (копія)', sum(s for _, _, s in items), s) for n, a, s, _ in f.sections if n == '.data']
        used = sum(s for *_, s in items)
        for j, (n, a, s) in enumerate(sorted(items, key=lambda q: q[1])):
            ax.barh(0, s, left=x, color=CLR[j % len(CLR)], alpha=.85, label=f'{n}: {s} Б'); x += s
        lim = max(used * 1.35, 64); ax.barh(0, lim - used, left=used, color='#e2e8f0'); ax.set_xlim(0, lim); ax.set_yticks([]); ax.grid(False)
        ax.set_title(f'{nm}: зайнято {used} Б ({used / size:.1%})', fontsize=11, loc='left'); ax.legend(loc='center left', bbox_to_anchor=(1.01, .5), fontsize=8.5, frameon=False); ax.set_xlabel('Зміщення, байти' if base != 0x08000000 else '')
    if title: fig.suptitle(title)
    fig.tight_layout(); return fig


# ---------------------------------------------------------------- регістри
def bitfield(fields, title='', width=32, value=None, figsize=None):
    """Рисунок регістра. fields — [(старший біт, молодший біт, 'назва'[, колір]), …]; value — число для підпису бітів."""
    rows = 1 if width <= 16 else 2; per = width // rows
    fig, ax = plt.subplots(figsize=figsize or (11, 1.15 * rows + .5)); ax.axis('off'); ax.grid(False)
    for r in range(rows):
        hi = width - 1 - r * per; y = (rows - 1 - r) * 1.7
        for b in range(per):
            bit = hi - b; ax.text(b + .5, y + 1.08, str(bit), ha='center', va='bottom', fontsize=8, color='#64748b'); ax.add_patch(Rectangle((b, y), 1, 1, fill=False, ec='#cbd5e1', lw=.8))
            if value is not None: ax.text(b + .5, y - .1, str(value >> bit & 1), ha='center', va='top', fontsize=9, family='monospace', color='#0f172a' if value >> bit & 1 else '#94a3b8')
        for j, f in enumerate(fields):
            h, l = min(f[0], hi), max(f[1], hi - per + 1)
            if h < l: continue
            c = f[3] if len(f) > 3 else CLR[j % len(CLR)]; ax.add_patch(Rectangle((hi - h, y), h - l + 1, 1, fc=c, alpha=.22, ec=c, lw=1.4))
            ax.text(hi - h + (h - l + 1) / 2, y + .5, f[2], ha='center', va='center', fontsize=9.5 if (h - l + 1) * 1.7 >= len(f[2]) else 7, color='#0f172a', rotation=0 if (h - l + 1) * 2.6 >= len(f[2]) else 90)
    ax.set_xlim(-.1, per + .1); ax.set_ylim(-.5, rows * 1.7 - .1)
    if title: ax.set_title(title, fontsize=12)
    return ax


def register_map(name, value=None, title=None):
    """Поля справжнього регістра з заголовного файлу ST: register_map('TIM2.CR1', mcu.reg('TIM2.CR1'))."""
    p, r = name.replace('->', '.').split('.'); k = f"{CHIP['periph'][p]['type']}_{r}_"
    f = sorted({n[len(k):]: (b + w - 1, b, n[len(k):]) for n, (b, w) in CHIP['fields'].items() if n.startswith(k)}.values(), key=lambda q: -q[0])
    f = [a for a in f if not any(b is not a and b[0] >= a[0] and b[1] <= a[1] and (b[0] - b[1] > a[0] - a[1] or b[2] < a[2]) for b in f)]      # імена окремих значень усередині поля
    v = '' if value is None else f' = 0x{value:08X}'
    return bitfield(f, title or f'{p}->{r}{v}', value=value)


def cppcheck(code, extra=''):
    """Статичний аналіз тексту програми програмою cppcheck."""
    import shutil, tempfile, subprocess
    if not shutil.which('cppcheck'): return 'cppcheck не встановлено (sudo apt install cppcheck)'
    d = tempfile.mkdtemp(); open(f'{d}/main.c', 'w', encoding='utf-8').write(code.lstrip('\n'))
    r = subprocess.run(['cppcheck', '--enable=warning,style,performance,portability', '--inline-suppr', '--suppress=missingIncludeSystem', '--suppress=missingInclude', '--suppress=unusedFunction', '--template={line}: {severity}: {message} [{id}]', '--quiet', *extra.split(), 'main.c'], cwd=d, capture_output=True, text=True)
    return (r.stdout + r.stderr).strip() or 'зауважень немає'

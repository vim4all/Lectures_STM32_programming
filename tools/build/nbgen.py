"""Генератор конспектів лекцій (структура як у Lectures_Basics_of_radio_electronics_in_Ukrainian)."""
import os, re, json, base64, sys, textwrap, html
import nbformat
from nbformat.v4 import new_notebook, new_markdown_cell, new_code_cell
from urllib.parse import quote

SCRATCH = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(SCRATCH))          # корінь репозиторію (tools/build/ → ../..)

LECTURES = [
    ('01', 'Вступ', 'Програмно-апаратні засоби на мікроконтролерах. Сімейство STM32'),
    ('02', 'Архітектура_Cortex_M4', 'Архітектура ядра Arm Cortex-M4 і карта пам\'яті'),
    ('03', 'Мова_C_для_мікроконтролерів', 'Мова C для мікроконтролерів: біти, регістри, volatile'),
    ('04', 'Компіляція', 'Від тексту програми до машинного коду: компіляція та оптимізація'),
    ('05', 'Компонування_і_запуск', 'Компонування, карта пам\'яті та запуск прошивки до main()'),
    ('06', 'Проєкт_та_налагодження', 'Проєкт STM32: CubeMX, CMake, HAL і налагодження'),
    ('07', 'Тактування_та_GPIO', 'Система тактування та порти введення-виведення GPIO'),
    ('08', 'Переривання', 'Переривання та винятки: NVIC, EXTI, SysTick'),
    ('09', 'Таймери', 'Таймери: відлік часу, ШІМ, вимірювання частоти'),
    ('10', 'UART', 'Послідовний інтерфейс UART і протокол команд'),
    ('11', 'SPI_та_I2C', 'Інтерфейси SPI та I²C: під\'єднання датчиків і радіомодулів'),
    ('12', 'АЦП_ЦАП_DMA', 'АЦП, ЦАП і прямий доступ до пам\'яті (DMA)'),
    ('13', 'Цифрове_оброблення_сигналів', 'Цифрове оброблення сигналів на STM32'),
    ('14', 'Архітектура_прошивки', 'Архітектура прошивки: автомати, RTOS, надійність і тестування'),
    ('15', 'ШІ_у_розробленні_прошивок', 'Штучний інтелект у розробленні програм для STM32'),
]
LABS = [
    ('1', 'Засоби_розроблення_та_GPIO', 'Засоби розроблення, збирання проєкту та порти GPIO'),
    ('2', 'Переривання_і_таймери', 'Система переривань і таймери STM32'),
    ('3', 'UART', 'Обмін даними з комп\'ютером через UART'),
    ('4', 'АЦП_ЦАП_DMA', 'Введення та оброблення аналогових сигналів: АЦП, ЦАП, DMA'),
    ('5', 'Розроблення_з_ШІ', 'Розроблення прошивки за допомогою штучного інтелекту'),
]
N_LECT = len(LECTURES)


def fname(num):
    for n, f, t in LABS:
        if n == num:
            return f'Лб{n}_{f}.ipynb'
    for n, f, t in LECTURES:
        if n == num:
            return f'Лекція_{n}_{f}.ipynb'
    raise KeyError(num)


def title(num):
    return dict((n, t) for n, f, t in LECTURES + LABS)[num]


def launch_line(name):
    """Binder and Colab buttons that open this notebook (in the contents cell, which the PDF leaves out)."""
    q = quote(name)
    return ('▶️ **Запустити онлайн** (у браузері, без встановлення): '
            f'[![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath={q}) '
            f'[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/{q})')


HIDE = {"jupyter": {"source_hidden": True}, "tags": ["hide-input"]}


class NB:
    def __init__(self, num):
        self.num = num
        self.cells = []

    # ---------- базові комірки ----------
    def md(self, text):
        self.cells.append(new_markdown_cell(textwrap.dedent(text).strip('\n')))

    def code(self, src, hidden=True):
        c = new_code_cell(textwrap.dedent(src).strip('\n'))
        if hidden:
            c.metadata.update(json.loads(json.dumps(HIDE)))
        self.cells.append(c)

    def c(self, name, src, opts='', hidden=False):
        """Комірка з прошивкою на C: %%stm32 назва [hal] [-O0] … (видима: це курс програмування)."""
        self.code(f'%%stm32 {name} {opts}'.rstrip() + '\n' + textwrap.dedent(src).strip('\n'), hidden=hidden)

    # ---------- шапка / зміст / налаштування ----------
    def header(self, topics):
        lis = '\n'.join(f'  <li>{t}</li>' for t in topics)
        self.md(f'''
---

<table style="width:100%">
  <tr>
    <th>
        <div style="text-align: center; background-color: #f0f0f0; padding: 20px; border-radius: 10px;">
<p style="text-align: center;"> Конспект лекцій з дисципліни: </p>
<p style="text-align: center;"><b><h2>«Проєктування програмно-апаратних засобів радіотехнічних систем»</h2></b></p>
<p style="text-align: center;"><b><h3>Лекція {int(self.num)}. {title(self.num)}</h3></b></p>
<p style="text-align: center;"> Національний університет «Чернігівська політехніка»</p>
<hr/>
<p style="text-align: center;"><b>Питання лекції:</b></p>
<ul style="text-align: left;">
{lis}
</ul>
</div>
    </th>
    <th>
<div style="text-align: center; background-color: #f0f0f0; padding: 20px; border-radius: 10px;">
<p style="text-align: center;"> <b>Викладач:</b> </p>
<p style="text-align: center;"> Доктор філософії</p>
<p style="text-align: center;"> Пахалюк Богдан Петрович</p>
<hr/>
<p style="text-align: center; font-size: 0.9em;">Лекція {int(self.num)} з {N_LECT}</p>
</div>
    </th>
  </tr>
</table>

---
''')

    def toc(self, items):
        """items: list of (level, text, anchor)"""
        lines = []
        for lvl, text, anc in items:
            lines.append('    ' * lvl + f'* [{text}](#{anc})')
        body = '\n'.join(lines)
        self.md(f'''
---

<p style="text-align: center;"><b>Зміст</b></p>

{body}

> 💡 Код демонстрацій та інтерактивних графіків **згорнуто**, щоб не відволікати від матеріалу. Щоб переглянути його, натисніть на «⋯» (або на смужку ліворуч від комірки). Для роботи інтерактивних елементів виконайте всі комірки: *Run → Run All Cells*. Позначка 🔬 — інтерактивна модель (повзунки), ⚙️ — справжня прошивка: код на C збирає GCC, а виконує емулятор STM32G431.

{launch_line(fname(self.num))}

---
''')

    def setup(self, extra=''):
        self.md('''
**Підключення бібліотек.** Пакет `stm32/` цього курсу збирає код на C компілятором `arm-none-eabi-gcc` (комірка `%%stm32`) і виконує отриманий машинний код в емуляторі мікроконтролера STM32G431 на основі Unicorn (`Board`). Модель наближена: тривалість інструкцій оцінено без тактів очікування Flash, тому остаточну перевірку завжди виконують на платі. Цю комірку потрібно виконати першою; у Google Colab вона спершу встановлює компілятор і бібліотеки (близько хвилини).
''')
        self.code(SETUP + ('\n' + textwrap.dedent(extra).strip('\n') if extra else ''), hidden=False)

    # ---------- оформлення блоків ----------
    def section(self, text, anchor, level=2):
        return f'{"#" * level} {text} <a class="anchor" id="{anchor}"></a>'

    def goals(self, items, title_='🎯 Мета вивчення розділу'):
        li = '\n'.join(f'> - {x}' for x in items)
        return f'''### {title_}

<div style="background-color: #eef2ff; padding: 16px 18px; border-radius: 10px; border-left: 4px solid #4f46e5; box-shadow: 0 1px 3px rgba(0,0,0,0.08);">

> Після вивчення цього розділу студент повинен вміти:
{li}

</div>
'''

    def concepts(self, rows):
        r = '\n'.join(f'| **{a}** | {b} |' for a, b in rows)
        return f'''
### 📖 Ключові поняття

| Поняття | Визначення |
|---------|-----------|
{r}
'''

    @staticmethod
    def box(kind, title_, text):
        styles = {
            'fact': ('💡 Цікаво знати', '#eff6ff', '#2563eb'),
            'mistake': ('⚠️ Типова помилка', '#fef2f2', '#dc2626'),
            'practice': ('⚡ Практичне застосування', '#fffbeb', '#f59e0b'),
            'summary': ('📌 Підсумок', '#f0fdf4', '#16a34a'),
            'note': ('📝 Зверніть увагу', '#f8fafc', '#64748b'),
        }
        head, bg, bd = styles[kind]
        if title_:
            head = f'{head}: {title_}'
        return f'''
---

### {head}

<div style="background-color: {bg}; padding: 16px 18px; border-radius: 10px; border-left: 4px solid {bd}; box-shadow: 0 1px 3px rgba(0,0,0,0.08);">

{textwrap.dedent(text).strip()}

</div>
'''

    def questions(self, title_, qa):
        # усередині <summary> Markdown не діє, тому `код` перетворюємо на <code>
        code_html = lambda s: re.sub(r'`([^`]+)`', lambda m: '<code>' + html.escape(m.group(1), quote=False) + '</code>', s)
        out = [f'\n---\n\n### ✅ Питання для самоперевірки: {title_}\n']
        for i, (q, a) in enumerate(qa, 1):
            out.append(f'''<details style="margin: 10px 0; padding: 10px 14px; background: #ecfdf5; border-radius: 8px; border-left: 3px solid #0d9488;">
<summary style="cursor: pointer; font-weight: 600; color: #0f766e;"><b>Питання {i}.</b> {code_html(q)}</summary>

> **Відповідь:** {a}

</details>
''')
        self.md('\n'.join(out))

    def problems(self, title_, items):
        out = [f'\n---\n\n### 📝 Задачі для самостійного розв\'язання: {title_}\n']
        for i, (task, sol) in enumerate(items, 1):
            out.append(f'''
<div style="background-color: #fff1f2; padding: 12px 18px; border-radius: 10px; border-left: 4px solid #e11d48; box-shadow: 0 1px 3px rgba(0,0,0,0.08); margin: 10px 0;">

**Задача {i}.** {task}

</div>

<details style="margin: 10px 0; padding: 10px 14px; background: #ecfdf5; border-radius: 8px; border-left: 3px solid #0d9488;">
<summary style="cursor: pointer; font-weight: 600; color: #0f766e;">Відповідь і розв'язання</summary>

> {sol}

</details>
''')
        self.md('\n'.join(out))

    def finish(self, summary_title, summary_text, refs_extra=()):
        self.md(f'''
---

## 📌 Підсумок лекції {int(self.num)}: {summary_title} <a class="anchor" id="summary"></a>

<div style="background-color: #f0fdf4; padding: 24px 18px; border-radius: 10px; border-left: 4px solid #16a34a; box-shadow: 0 1px 3px rgba(0,0,0,0.08);">

{textwrap.dedent(summary_text).strip()}

</div>
''')
        extra = ''.join(f'\n{i}. {r}' for i, r in enumerate(refs_extra, 6))
        self.md(f'''
---

## 📚 Рекомендована література та ресурси <a class="anchor" id="references"></a>

**Основна література**

1. STMicroelectronics. RM0440: STM32G4 series advanced Arm-based 32-bit MCUs. Reference manual.
2. STMicroelectronics. PM0214: STM32 Cortex-M4 MCUs and MPUs programming manual.
3. Yiu J. The Definitive Guide to Arm Cortex-M3 and Cortex-M4 Processors. — 3rd ed. — Newnes, 2013.

**Додаткова література**

4. STMicroelectronics. DS12589: STM32G431x6/x8/xB datasheet.
5. STMicroelectronics. UM2505: STM32G4 Nucleo-64 boards (MB1367). User manual.{extra}

**Програмні інструменти, що використовуються в конспекті**

- [GNU Arm Embedded Toolchain](https://developer.arm.com/Tools%20and%20Software/GNU%20Toolchain): компілятор `arm-none-eabi-gcc`
- [STM32_C_Template](https://github.com/vim4all/STM32_C_Template): шаблон проєкту (CubeMX, CMake, OpenOCD), на якому побудовано лабораторні роботи
- [Unicorn Engine](https://www.unicorn-engine.org/) і [Capstone](https://www.capstone-engine.org/): виконання та дизасемблювання машинного коду Cortex-M4
- [SchemDraw](https://schemdraw.readthedocs.io/), [NumPy](https://numpy.org/doc/), [Matplotlib](https://matplotlib.org/), [ipywidgets](https://ipywidgets.readthedocs.io/): схеми, розрахунки, графіки, інтерактивні елементи
''')
        self.footer()

    def footer(self):
        """Navigation footer. The links sit in a <div> with blank lines around them: Markdown inside a
        <p> line is not parsed by Jupyter/GitHub and would show up as raw [..](..) text."""
        prev_ = f'{int(self.num) - 1:02d}'
        next_ = f'{int(self.num) + 1:02d}'
        parts = []
        if int(self.num) > 1:
            parts.append(f'⬅️ [Лекція {int(prev_)}. {title(prev_)}]({fname(prev_)})')
        if int(self.num) < N_LECT:
            parts.append(f'[Лекція {int(next_)}. {title(next_)}]({fname(next_)}) ➡️')
        nav = ' &nbsp;|&nbsp; '.join(parts)
        self.md(f'''
---

<div align="center">

{nav}

📖 [Глосарій термінів](Глосарій.md) &nbsp;·&nbsp; [Зміст курсу](README.md)

</div>

*Конспект підготовлено: Пахалюк Богдан Петрович, НУ «Чернігівська політехніка»*
''')

    # ---------- збереження / виконання ----------
    def save(self, execute=True):
        nb = new_notebook(cells=self.cells)
        nb.metadata = {
            'kernelspec': {'display_name': 'Python 3 (ipykernel)', 'language': 'python', 'name': 'python3'},
            'language_info': {'name': 'python', 'version': '3.12.3'},
        }
        path = os.path.join(REPO, fname(self.num))
        nbformat.write(nb, path)
        if execute:
            return run(path)
        return path


class Lab(NB):
    """Лабораторна робота: та сама картка, зміст і нижня навігація, що й у лекціях."""
    def header(self, goals):
        super().header(goals)
        c = self.cells[-1]
        c.source = (c.source.replace('Конспект лекцій з дисципліни:', 'Лабораторна робота з дисципліни:')
                    .replace(f'Лекція {int(self.num)}. ', f'Лабораторна робота {int(self.num)}. ')
                    .replace('Питання лекції:', 'Мета роботи:')
                    .replace(f'Лекція {int(self.num)} з {N_LECT}', f'Лабораторна робота {int(self.num)} з {len(LABS)}'))

    def conclusions(self):
        self.md("""
---

## Висновки <a class="anchor" id="conclusions"></a>

*(заповнюється студентом)*
""")

    def footer(self):
        n = int(self.num); parts = []
        if n > 1:
            parts.append(f'⬅️ [Лабораторна робота {n-1}. {title(str(n-1))}]({fname(str(n-1))})')
        if n < len(LABS):
            parts.append(f'[Лабораторна робота {n+1}. {title(str(n+1))}]({fname(str(n+1))}) ➡️')
        nav = ' &nbsp;|&nbsp; '.join(parts)
        self.md(f"""
---

<div align="center">

{nav}

📖 [Глосарій термінів](Глосарій.md) &nbsp;·&nbsp; [Зміст курсу](README.md)

</div>

*Лабораторну роботу підготовлено: Пахалюк Богдан Петрович, НУ «Чернігівська політехніка»*
""")


def run(path):
    from nbclient import NotebookClient
    from nbclient.exceptions import CellTimeoutError
    for attempt in range(3):          # nbclient зрідка «губить» відповідь ядра після комірки з віджетом — повторюємо
        nb = nbformat.read(path, as_version=4)
        client = NotebookClient(nb, timeout=90, kernel_name='python3',
                                resources={'metadata': {'path': REPO}}, store_widget_state=True,
                                record_timing=False)   # no per-cell timestamps in the saved notebook
        try:
            client.execute(); break
        except CellTimeoutError:
            print(f'  timeout, attempt {attempt + 1} — retry')
    else:
        raise RuntimeError('notebook execution kept timing out')
    # помилки всередині віджетів
    problems = []
    state = nb.metadata.get('widgets', {}).get('application/vnd.jupyter.widget-state+json', {}).get('state', {})
    for mid, m in state.items():
        for out in m.get('state', {}).get('outputs', []):
            if out.get('output_type') == 'error':
                problems.append(f"{out['ename']}: {out['evalue']}")
            if out.get('output_type') == 'stream' and out.get('name') == 'stderr':
                problems.append('stderr: ' + out.get('text', '')[:300])
    for i, c in enumerate(nb.cells):
        if c.cell_type == 'code':
            for o in c.get('outputs', []):
                if o.get('output_type') == 'stream' and o.get('name') == 'stderr':
                    problems.append(f'cell {i} stderr: ' + o.get('text', '')[:300])
    nbformat.write(nb, path)
    dump_images(path)
    if problems:
        print('PROBLEMS:', *problems, sep='\n  ')
    return path


def dump_images(path):
    """Зберігає всі PNG-виходи (включно з виходами віджетів) для візуальної перевірки."""
    nb = nbformat.read(path, as_version=4)
    num = os.path.basename(path).split('_')[0] + '_' + os.path.basename(path).split('_')[1][:12]
    outdir = os.path.join(SCRATCH, 'imgs', num)
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        os.remove(os.path.join(outdir, f))
    k = 0
    state = nb.metadata.get('widgets', {}).get('application/vnd.jupyter.widget-state+json', {}).get('state', {})
    for i, c in enumerate(nb.cells):
        if c.cell_type != 'code':
            continue
        outs = list(c.get('outputs', []))
        # outputs inside widgets referenced by this cell
        for o in c.get('outputs', []):
            mid = o.get('data', {}).get('application/vnd.jupyter.widget-view+json', {}).get('model_id')
            stack = [mid] if mid else []
            while stack:
                m = stack.pop()
                st = state.get(m, {}).get('state', {})
                outs += st.get('outputs', [])
                stack += [ch.replace('IPY_MODEL_', '') for ch in st.get('children', [])]
        for j, o in enumerate(outs):
            data = o.get('data', {})
            if 'image/png' in data:
                fn = os.path.join(outdir, f'c{i:02d}_{j}.png')
                with open(fn, 'wb') as fh:
                    fh.write(base64.b64decode(data['image/png']))
                k += 1
    print(f'{os.path.basename(path)}: {k} images -> {outdir}')


SETUP = r'''
import sys, os
if 'google.colab' in sys.modules and not os.path.isdir('stm32'):   # Google Colab: компілятор і бібліотеки (~1 хв)
    !apt-get -qq install -y gcc-arm-none-eabi libnewlib-arm-none-eabi cppcheck cmake ninja-build > /dev/null
    %pip install -q unicorn==2.1.4 capstone==5.0.9 pyelftools==0.33 schemdraw==0.23
    !git clone -q --depth 1 https://github.com/vim4all/Lectures_STM32_programming.git /content/STM32
    %cd /content/STM32

import warnings
warnings.filterwarnings('ignore', message='Unable to import Axes3D')
import math, struct
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from ipywidgets import interact, interactive, fixed, HBox, VBox, Output
import ipywidgets as widgets
from IPython.display import display, HTML, Markdown
%matplotlib inline
try:                                     # схеми й графіки — лише PNG (менший розмір зошитів)
    get_ipython().display_formatter.formatters['image/svg+xml'].enabled = False
except Exception:
    pass

from stm32.nb import *                   # %%stm32, fw, build, cc, host_test, Board, scope, memory_map, bitfield, register_map
from stm32 import nb as _nb; _nb.register()

import schemdraw
import schemdraw.elements as elm
from schemdraw import flow, logic
elm.style(elm.STYLE_IEC)                 # умовні позначення за ДСТУ/IEC: резистор — прямокутник

plt.rcParams.update({
    'figure.figsize': (8, 4), 'axes.grid': True, 'grid.alpha': 0.3,
    'axes.labelsize': 12, 'axes.titlesize': 13, 'lines.linewidth': 2,
    'font.size': 11,
})
'''

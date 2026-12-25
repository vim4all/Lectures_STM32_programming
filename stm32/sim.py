"""Навчальний емулятор STM32G431RB (плата NUCLEO-G431RB).

Машинний код прошивки виконує Unicorn (ядро Cortex-M4F з QEMU), а периферію, переривання й час моделює цей файл.
Це НЕ потактова модель: тривалість інструкцій оцінено за таблицями Cortex-M4 без тактів очікування Flash.
Зате адреси, біти регістрів, прапорці та вектори ті самі, що в реальному МК (stm32/chip.json зібрано з файлів ST).

    mcu = Board(fw)                  # fw — результат build(...)
    mcu.press(t=0.010)               # натиснути B1 о 10 мс
    mcu.uart_send(b'led on\r')       # байти від «комп'ютера»
    mcu.run(ms=100)
    mcu.uart_text(), mcu.trace('PA5'), mcu.reg('TIM2.ARR'), mcu.var('counter')
"""
import heapq, itertools, json, math, os, struct
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn import UC_HOOK_MEM_WRITE, UC_PROT_READ, UC_PROT_EXEC, UC_HOOK_CODE, UC_HOOK_BLOCK, UC_HOOK_INTR, UC_HOOK_MEM_INVALID, UC_HOOK_INSN_INVALID, UC_HOOK_MEM_READ
from unicorn import arm_const as A
import capstone

CHIP = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'chip.json')))
INF = float('inf')
FLASH, FLASH_SIZE, RAM, RAM_SIZE = 0x08000000, 128 * 1024, 0x20000000, 32 * 1024
VDD = 3.3
_G = [getattr(A, f'UC_ARM_REG_{r}') for r in ('R0', 'R1', 'R2', 'R3', 'R12', 'LR')]
_S = [getattr(A, f'UC_ARM_REG_S{i}') for i in range(16)]
IRQ_NAME = {v: k for k, v in CHIP['irq'].items()}
EXC = {1: 'Reset', 2: 'NMI', 3: 'HardFault', 4: 'MemManage', 5: 'BusFault', 6: 'UsageFault',
       11: 'SVC', 12: 'DebugMon', 14: 'PendSV', 15: 'SysTick'}


def exc_name(n):
    return EXC.get(n) or IRQ_NAME.get(n - 16, f'IRQ{n - 16}')


class SimError(RuntimeError):
    pass


# ====================================================================== периферія
class Periph:
    """Блок регістрів: self.r[зміщення] — значення; нащадок перевизначає read/write."""
    reset = {}

    def __init__(self, m, name):
        self.m, self.name = m, name
        info = CHIP['periph'][name]
        self.base, self.off = info['base'], CHIP['structs'][info['type']]
        self.names = {v: k for k, v in self.off.items()}
        self.r = {}
        self.init()

    def init(self):
        self.r = {self.off[k]: v for k, v in self.reset.items()}

    def g(self, reg): return self.r.get(self.off[reg], 0)
    def s(self, reg, v): self.r[self.off[reg]] = v & 0xFFFFFFFF
    def setb(self, reg, mask): self.s(reg, self.g(reg) | mask)
    def clrb(self, reg, mask): self.s(reg, self.g(reg) & ~mask)

    def read(self, reg): return self.g(reg)
    def write(self, reg, v): self.s(reg, v)

    def rd(self, off, size):
        reg = self.names.get(off & ~3) or self.names.get(off)
        v = self.read(reg) if reg else 0
        return (v >> (8 * (off & 3))) & ((1 << (8 * size)) - 1)

    def wr(self, off, size, v):
        reg = self.names.get(off & ~3) or self.names.get(off)
        if not reg: return
        if size < 4:                                   # запис байта / півслова
            sh = 8 * (off & 3); mask = ((1 << (8 * size)) - 1) << sh
            v = (self.g(reg) & ~mask) | (v << sh & mask)
        self.write(reg, v & 0xFFFFFFFF)


class RCC(Periph):
    reset = {'CR': 0x500, 'CFGR': 0x5, 'PLLCFGR': 0x1000, 'CSR': 0x0C000000, 'AHB1ENR': 0x100}

    def write(self, reg, v):
        if reg == 'CR':
            for on, rdy in ((8, 10), (16, 17), (24, 25)):          # HSI16, HSE, PLL: одразу «готові»
                v = v | 1 << rdy if v >> on & 1 else v & ~(1 << rdy)
        elif reg == 'CFGR':
            v = (v & ~0xC) | (v & 3) << 2
        elif reg in ('CSR', 'CRRCR', 'BDCR'):
            v = v | 2 if v & 1 else v & ~2
            if reg == 'CSR' and v >> 23 & 1: v &= 0x007FFFFF
        old = self.g(reg)
        self.s(reg, v)
        if reg.startswith(('AHB', 'APB')) and 'RSTR' in reg:
            for n, (r, b) in CHIP['clk'].items():
                if r.replace('ENR', 'RSTR') == reg and v >> b & 1 and n in self.m.p: self.m.p[n].init()
        if reg in ('CR', 'CFGR', 'PLLCFGR', 'CCIPR') and old != v: self.m.clock_changed()

    def sysclk(self):
        sws = self.g('CFGR') >> 2 & 3
        if sws == 1: return 16e6
        if sws == 2: return self.m.hse
        if sws == 3: return self.pll('R')
        return 16e6

    def pll(self, out):
        c = self.g('PLLCFGR')
        src = {2: 16e6, 3: self.m.hse}.get(c & 3, 0)
        vco = src / ((c >> 4 & 15) + 1) * (c >> 8 & 0x7F)
        if out == 'R': return vco / (2 * (c >> 25 & 3) + 2)
        if out == 'Q': return vco / (2 * (c >> 21 & 3) + 2)
        return vco / (c >> 27 & 31 or (17 if c >> 17 & 1 else 7))

    def clocks(self):
        c = self.g('CFGR'); sys = self.sysclk()
        h = c >> 4 & 15; hclk = sys / (1 if h < 8 else (2, 4, 8, 16, 64, 128, 256, 512)[h - 8])
        div = lambda x: 1 if x < 4 else 2 ** (x - 3)
        d1, d2 = div(c >> 8 & 7), div(c >> 11 & 7)
        return dict(sysclk=sys, hclk=hclk, pclk1=hclk / d1, pclk2=hclk / d2,
                    tim1=hclk if d1 == 1 else 2 * hclk / d1, tim2=hclk if d2 == 1 else 2 * hclk / d2)


class FlashIf(Periph):
    reset = {'ACR': 0x40601, 'CR': 0xC0000000}


class PWR(Periph):
    reset = {'CR1': 0x200, 'CR5': 0x100}


class Gpio(Periph):
    def init(self):
        self.port = self.name[-1]
        super().init()
        self.s('MODER', {'A': 0xABFFFFFF, 'B': 0xFFFFFEBF}.get(self.port, 0xFFFFFFFF))
        self.s('PUPDR', {'A': 0x64000000, 'B': 0x100}.get(self.port, 0))
        self.s('OSPEEDR', {'A': 0x0C000000, 'B': 0xC0}.get(self.port, 0))

    def read(self, reg):
        if reg == 'IDR': return sum(self.m.level(f'P{self.port}{i}') << i for i in range(16) if self.mode(i) != 3)
        return 0 if reg in ('BSRR', 'BRR') else self.g(reg)

    def mode(self, i): return self.g('MODER') >> 2 * i & 3
    def af(self, i): return str(self.g('AFR0' if i < 8 else 'AFR1') >> 4 * (i % 8) & 15)

    def write(self, reg, v):
        old = self.g('ODR')
        if reg == 'BSRR': reg, v = 'ODR', (old & ~(v >> 16)) | (v & 0xFFFF)
        elif reg == 'BRR': reg, v = 'ODR', old & ~(v & 0xFFFF)
        elif reg == 'IDR': return
        changed = 0xFFFF
        if reg == 'ODR': changed = (old ^ v) & 0xFFFF
        elif reg in ('MODER', 'PUPDR'): d = self.g(reg) ^ v; changed = sum((d >> 2 * i & 3 != 0) << i for i in range(16))
        elif reg in ('AFR0', 'AFR1'): d = self.g(reg) ^ v; k = 8 * (reg == 'AFR1'); changed = sum((d >> 4 * i & 15 != 0) << i + k for i in range(8))
        elif reg == 'OTYPER': changed = (self.g(reg) ^ v) & 0xFFFF
        else: changed = 0
        self.s(reg, v)
        for i in range(16):
            if changed >> i & 1: self.m.pin_update(f'P{self.port}{i}')


class Exti(Periph):
    def write(self, reg, v):
        if reg == 'PR1': self.s('PR1', self.g('PR1') & ~v)
        elif reg == 'SWIER1':
            self.setb('PR1', v & self.g('IMR1'))
        else: self.s(reg, v)
        self.irqs()

    def irqs(self):
        a = self.g('PR1') & self.g('IMR1')
        for i in range(5): self.m.line(f'EXTI{i}', a >> i & 1)
        self.m.line('EXTI9_5', a & 0x3E0); self.m.line('EXTI15_10', a & 0xFC00)

    def edge(self, pin, lvl):
        i = int(pin[2:])
        sel = self.m.p['SYSCFG'].g(f'EXTICR{i // 4}') >> 4 * (i % 4) & 7
        if 'ABCDEFG'[sel] != pin[1]: return
        if self.g('RTSR1' if lvl else 'FTSR1') >> i & 1 and self.g('IMR1') >> i & 1:
            self.setb('PR1', 1 << i); self.irqs()


class Tim(Periph):
    """Лічильник, 4 канали порівняння/захоплення, вгору/вниз/по центру, енкодер, скидання від входу, TRGO."""
    BITS32 = ('TIM2',)

    def init(self):
        super().init()
        self.max = 0xFFFFFFFF if self.name in self.BITS32 else 0xFFFF
        self.s('ARR', self.max)
        self.psc = 0; self.arr = self.max; self.ccr = [0] * 4      # «тіньові» регістри
        self.cnt = 0; self.down = False; self.t0 = 0.0; self.gen = getattr(self, 'gen', 0) + 1
        self.ref = [0] * 4; self.on = False; self.rep = 0
        self.nch = {'TIM6': 0, 'TIM7': 0, 'TIM15': 2, 'TIM16': 1, 'TIM17': 1}.get(self.name, 4)

    def fck(self): return self.m.clk['tim2' if self.name in ('TIM1', 'TIM8', 'TIM15', 'TIM16', 'TIM17') else 'tim1']
    def tick(self): return (self.psc + 1) / self.fck()
    def sms(self): c = self.g('SMCR'); return c & 7 | (c >> 16 & 1) << 3
    def internal(self): return self.on and self.sms() not in (1, 2, 3, 7)
    def cms(self): return self.g('CR1') >> 5 & 3
    def ocm(self, c): r = self.g('CCMR1' if c < 2 else 'CCMR2') >> 8 * (c % 2); return (r >> 4 & 7) | (r >> 16 & 1) << 3
    def ccs(self, c): return self.g('CCMR1' if c < 2 else 'CCMR2') >> 8 * (c % 2) & 3

    # --- час
    def sync(self):
        """Перевести лічильник до поточного моменту (між подіями він рахує монотонно)."""
        if not self.internal(): self.t0 = self.m.t; return
        n = int((self.m.t - self.t0) / self.tick() + 1e-6)
        if n <= 0: return
        self.t0 += n * self.tick()
        self.cnt = max(self.cnt - n, 0) if self.down else min(self.cnt + n, max(self.arr, self.cnt))

    def schedule(self):
        self.gen += 1
        if not self.internal() or (self.arr == 0): return
        if self.down:
            stops = [c for c in self._cmp() if c < self.cnt]
            n = self.cnt - max(stops) if stops else (self.cnt + 1 if not self.cms() else self.cnt)
        else:
            stops = [c for c in self._cmp() if self.cnt < c <= self.arr]
            top = self.arr if self.cms() else self.arr + 1
            n = min(stops) - self.cnt if stops else (top - self.cnt if top > self.cnt else self.max + 1 - self.cnt)
        self.m.at(self.t0 + max(n, 1) * self.tick(), self._event, self.gen)

    def _cmp(self): return [self.ccr[c] for c in range(self.nch) if self.ccs(c) == 0 and (self.g('CCER') >> 4 * c & 5 or self.g('DIER') >> 1 + c & 1 or self.g('DIER') >> 9 + c & 1 or self.g('CR2') >> 4 & 7 >= 4)]

    def _event(self, gen):
        if gen != self.gen: return
        T = self.tick()
        n = round((self.m.t - self.t0) / T); self.t0 += n * T
        if self.down:
            c = self.cnt - n
            if c < 0: self.cnt = self.arr; self.update()
            else:
                self.cnt = c
                if self.cms() and c == 0: self.down = False; self.update()
        else:
            c = self.cnt + n
            if not self.cms() and c > self.arr: self.cnt = 0; self.update()
            else:
                self.cnt = c
                if self.cms() and c >= self.arr: self.down = True; self.update()
        if self.on: self.compare(); self.schedule()

    def update(self, sw=False):
        """Подія оновлення (UEV)."""
        cr1 = self.g('CR1')
        if cr1 & 2: return
        if self.name in ('TIM1', 'TIM8', 'TIM15', 'TIM16', 'TIM17') and not sw:
            if self.rep > 0: self.rep -= 1; return
        self.rep = self.g('RCR') & 0xFF
        self.psc = self.g('PSC') & 0xFFFF; self.arr = self.g('ARR') & self.max
        for c in range(4): self.ccr[c] = self.g(f'CCR{c + 1}') & self.max
        if not (sw and cr1 & 4):
            self.setb('SR', 1)
            if self.g('DIER') >> 8 & 1: self.m.dma_request(f'{self.name}_UP')
        if cr1 & 8 and not sw: self.clrb('CR1', 1); self.on = False
        if self.g('CR2') >> 4 & 7 == 2: self.m.trigger(f'{self.name}_TRGO')
        self.irqs()

    def compare(self, force=False):
        for c in range(self.nch):
            if self.ccs(c): continue
            m = self.ocm(c); cc = self.ccr[c]; hit = self.cnt == cc
            if hit and not force:
                self.setb('SR', 2 << c)
                if self.g('DIER') >> 9 + c & 1: self.m.dma_request(f'{self.name}_CH{c + 1}')
            old = self.ref[c]
            if m in (6, 7):
                a = self.cnt <= cc if self.down else self.cnt < cc
                self.ref[c] = int(a if m == 6 else not a)
            elif m == 4: self.ref[c] = 0
            elif m == 5: self.ref[c] = 1
            elif hit and not force: self.ref[c] = {1: 1, 2: 0, 3: 1 - old}.get(m, old)
            if self.g('CR2') >> 4 & 7 == 4 + c and self.ref[c] and not old: self.m.trigger(f'{self.name}_TRGO')
        self.irqs(); self.outputs()

    def outputs(self):
        for c in range(self.nch):
            self.m.signal(f'{self.name}_CH{c + 1}'); self.m.signal(f'{self.name}_CH{c + 1}N')

    def out(self, sig):
        """Рівень на виході CHx / CHxN або None (вихід вимкнено). Мертвий час подано затримкою фронту."""
        ch = sig.split('_CH')[1]; c = int(ch[0]) - 1; neg = ch.endswith('N')
        if self.ccs(c): return None
        en = self.g('CCER') >> 4 * c & 15
        if self.name in ('TIM1', 'TIM8', 'TIM15', 'TIM16', 'TIM17') and not self.g('BDTR') >> 15 & 1: return 0 if en & 5 else None
        if not en >> (2 if neg else 0) & 1: return None
        both = en & 5 == 5
        return int((self.ref[c] ^ (neg and both)) ^ (en >> (3 if neg else 1) & 1))

    def deadtime(self):
        d = self.g('BDTR') & 0xFF; T = 1 / self.fck() * (1, 2, 4, 1)[self.g('CR1') >> 8 & 3]
        if d < 128: return d * T
        if d < 192: return (64 + (d & 63)) * 2 * T
        if d < 224: return (32 + (d & 31)) * 8 * T
        return (32 + (d & 31)) * 16 * T

    def irqs(self):
        a = self.g('SR') & self.g('DIER') & 0x5F; n = self.name; L = self.m.line
        if n in ('TIM1', 'TIM8'):
            L({'TIM1': 'TIM1_UP_TIM16', 'TIM8': 'TIM8_UP'}[n], a & 1, n); L(f'{n}_CC', a & 0x1E)
        elif n in ('TIM15', 'TIM16', 'TIM17'): L({'TIM15': 'TIM1_BRK_TIM15', 'TIM16': 'TIM1_UP_TIM16', 'TIM17': 'TIM1_TRG_COM_TIM17'}[n], a, n)
        else: L({'TIM6': 'TIM6_DAC'}.get(n, n), a, n)

    # --- входи
    def edge(self, c, lvl, src=True):
        """Фронт на вході TIx (c = 0…3)."""
        sms = self.sms()
        ti = [self.m.sig_level(f'{self.name}_CH{k + 1}') for k in range(2)]
        ts = self.g('SMCR') >> 4 & 7
        inv = lambda k: self.g('CCER') >> 4 * k + 1 & 1
        if sms in (1, 2, 3) and self.on and c < 2:                 # енкодер
            if (c == 1 and sms in (1, 3)) or (c == 0 and sms in (2, 3)):
                a, b = ti[0] ^ inv(0), ti[1] ^ inv(1)
                up = (a != b) if c == 0 else (a == b)
                self.cnt += 1 if up else -1
                if self.cnt > self.arr: self.cnt = 0; self.setb('SR', 1)
                if self.cnt < 0: self.cnt = self.arr; self.setb('SR', 1)
                if up: self.clrb('CR1', 16)
                else: self.setb('CR1', 16)
        self.sync()
        for k in range(self.nch):                                  # захоплення (канал k слухає TI k або сусідній)
            sel = self.ccs(k)
            if not sel or not self.g('CCER') >> 4 * k & 1: continue
            if (k if sel == 1 else k ^ 1) != c or sel == 3: continue
            pol = self.g('CCER') >> 4 * k & 0xA
            if pol == 0xA or (pol == 0 and lvl) or (pol == 2 and not lvl):
                if self.g('SR') >> 1 + k & 1: self.setb('SR', 0x200 << k)
                self.s(f'CCR{k + 1}', self.cnt); self.setb('SR', 2 << k)
                if self.g('DIER') >> 9 + k & 1: self.m.dma_request(f'{self.name}_CH{k + 1}')
        if c < 2 and ts == 5 + c and (lvl ^ inv(c)):               # режим веденого: TI1FP1 / TI2FP2
            if sms == 4: self.cnt = 0; self.t0 = self.m.t; self.update(sw=True); self.setb('SR', 0x40)
            elif sms == 7 and self.on:
                self.cnt += 1
                if self.cnt > self.arr: self.cnt = 0; self.update()
            elif sms == 6 and not self.on: self.setb('CR1', 1); self.on = True; self.t0 = self.m.t
        self.irqs(); self.schedule()

    # --- регістри
    def read(self, reg):
        if reg == 'CNT': self.sync(); return self.cnt
        if reg == 'CR1': self.sync(); return self.g('CR1') & ~16 | (16 if self.down else self.g('CR1') & 16 if self.sms() in (1, 2, 3) else 0)
        if reg.startswith('CCR') and reg[3:] in '1234' and self.ccs(int(reg[3]) - 1): self.clrb('SR', 1 << int(reg[3])); self.irqs()
        return 0 if reg == 'EGR' else self.g(reg)

    def write(self, reg, v):
        self.sync()
        if reg == 'SR': self.s('SR', self.g('SR') & v); self.irqs(); return
        if reg == 'EGR':
            if v & 1: self.cnt = self.arr if self.down else 0; self.t0 = self.m.t; self.update(sw=True)
            for c in range(4):
                if v >> 1 + c & 1: self.setb('SR', 2 << c)
            self.irqs()
        elif reg == 'CNT': self.cnt = v & self.max; self.t0 = self.m.t
        elif reg == 'CR1':
            on = bool(v & 1); self.s('CR1', v)
            if on and not self.on: self.t0 = self.m.t
            self.on = on
            if not v & 0x60: self.down = bool(v & 16)
        else:
            self.s(reg, v)
            if reg == 'ARR' and not self.g('CR1') & 0x80: self.arr = v & self.max
            if reg[:3] == 'CCR' and reg[3:] in '1234':
                c = int(reg[3]) - 1
                if not self.g('CCMR1' if c < 2 else 'CCMR2') >> 8 * (c % 2) + 3 & 1: self.ccr[c] = v & self.max
        self.compare(force=True); self.schedule()


class Usart(Periph):
    reset = {'ISR': 0xC0}

    def init(self):
        super().init()
        self.shift = None; self.rx_t = 0; self.host_baud = getattr(self, 'host_baud', None)
        self.gen = getattr(self, 'gen', 0) + 1

    def baud(self):
        brr = self.g('BRR')
        if not brr: return None
        lo = 0x300 if self.name == 'LPUART1' else 16
        if brr < lo: self.m.warn(f'{self.name}: BRR = {brr}, а має бути не менше {lo} (RM0440)')
        n = {'USART1': 0, 'USART2': 2, 'USART3': 4, 'UART4': 6, 'LPUART1': 10}[self.name]
        src = self.m.p['RCC'].g('CCIPR') >> n & 3
        f = [self.m.clk['pclk2' if self.name == 'USART1' else 'pclk1'], self.m.clk['sysclk'], 16e6, 32768][src]
        f /= (1, 2, 4, 6, 8, 10, 12, 16, 32, 64, 128, 256)[min(self.g('PRESC') & 15, 11)]
        if self.name == 'LPUART1': return 256 * f / brr
        if self.g('CR1') >> 15 & 1: return 2 * f / (brr & 0xFFF0 | (brr & 7) << 1)
        return f / brr

    def on(self, bit): c = self.g('CR1'); return c & 1 and c >> bit & 1

    def read(self, reg):
        if reg == 'RDR': self.clrb('ISR', 1 << 5); self.irqs(); return self.g('RDR')
        return self.g(reg)

    def write(self, reg, v):
        if reg == 'ISR' or reg == 'RDR': return
        if reg == 'ICR': self.clrb('ISR', v & 0x121BDF); self.irqs(); return
        if reg == 'TDR':
            if not self.on(3): return
            self.s('TDR', v & 0x1FF); self.clrb('ISR', 0xC0); self._load(); self.irqs(); return
        if reg == 'RQR':
            if v & 8: self.clrb('ISR', 32)
            return
        old = self.g('CR1'); self.s(reg, v)
        if reg == 'CR1':
            self.setb('ISR', (v >> 3 & 1) << 21 | (v >> 2 & 1) << 22) if v & 1 else self.clrb('ISR', 3 << 21)
            if v & 1 and v >> 3 & 1 and not (old & 1 and old >> 3 & 1): self.setb('ISR', 0xC0)
            self.m.signal(f'{self.name}_TX')
        self.irqs(); self.dma()

    def _load(self):
        """TDR → зсувний регістр, якщо той вільний."""
        if self.shift is not None or self.g('ISR') & 0x80: return
        b = self.baud()
        if not b: self.m.warn(f'{self.name}: BRR = 0, передавання неможливе'); return
        self.shift = self.g('TDR') & 0xFF; self.setb('ISR', 0x80)
        t = self.m.t; bits = [0] + [self.shift >> i & 1 for i in range(8)] + [1]
        self.m.uart_frame(self, t, bits, b)
        self.gen += 1; self.m.at(t + 10 / b, self._done, self.gen)

    def _done(self, gen):
        if gen != self.gen: return
        self.shift = None
        if not self.g('ISR') & 0x80: self._load()
        else: self.setb('ISR', 0x40)
        self.irqs(); self.dma()

    def dma(self):
        c3 = self.g('CR3')
        if c3 >> 7 & 1 and self.on(3) and self.g('ISR') & 0x80: self.m.dma_request(f'{self.name}_TX')

    def receive(self, bits, host_baud):
        """Кадр з лінії RX: МК відбирає біти посередині СВОГО бітового інтервалу."""
        b = self.baud()
        if not (b and self.on(2)): return
        s = [bits[min(int((k + .5) * host_baud / b), 10)] for k in range(10)]
        if self.g('ISR') & 32: self.setb('ISR', 8); self.irqs(); return      # ORE: байт втрачено
        self.s('RDR', sum(x << i for i, x in enumerate(s[1:9])))
        self.setb('ISR', 32 | (0 if s[9] else 2))
        self.rx_t = self.m.t; self.m.at(self.m.t + 10 / b, self._idle, self.m.t)
        if self.g('CR3') >> 6 & 1: self.m.dma_request(f'{self.name}_RX')
        self.irqs()

    def _idle(self, t):
        if t == self.rx_t: self.setb('ISR', 16); self.irqs()

    def irqs(self):
        i, c = self.g('ISR'), self.g('CR1')
        a = c & 1 and ((i & c & 0x1F0 & ~0x20) or (c >> 5 & 1 and i & 0x28) or (self.g('CR3') & 1 and i & 0xE))
        self.m.line(self.name, a)


class Dma(Periph):
    """DMA1 / DMA2 разом зі своїми каналами."""
    def init(self):
        super().init()
        self.n = int(self.name[3]); self.ch = [dict(CCR=0, CNDTR=0, CPAR=0, CMAR=0, p=0, m=0, n=0) for _ in range(6)]

    def rd(self, off, size):
        if off < 8: return self.g('ISR') if off == 0 else 0
        c, k = divmod(off - 8, 20)
        return self.ch[c].get(('CCR', 'CNDTR', 'CPAR', 'CMAR', '')[k // 4], 0) if c < 6 else 0

    def wr(self, off, size, v):
        if off == 4:
            for c in range(6):
                f = v >> 4 * c & 15
                self.clrb('ISR', (15 if f & 1 else f) << 4 * c)
            return self.irqs()
        c, k = divmod(off - 8, 20)
        if off < 8 or c > 5: return
        ch = self.ch[c]; reg = ('CCR', 'CNDTR', 'CPAR', 'CMAR', '')[k // 4]
        en = ch['CCR'] & 1
        if reg != 'CCR' and en: return                   # налаштування каналу змінюють лише при EN = 0
        ch[reg] = v
        if reg == 'CCR' and v & 1 and not en:
            ch.update(p=ch['CPAR'], m=ch['CMAR'], n=ch['CNDTR'])
            if v >> 14 & 1:
                while ch['CCR'] & 1 and ch['CNDTR']: self.xfer(c)
            else: self.m.dma_kick(self.request(c))
        self.irqs()

    def request(self, c): return self.m.dmamux[c + 6 * (self.n - 1)] & 0x7F

    def xfer(self, c):
        ch = self.ch[c]; r = ch['CCR']
        if not r & 1 or not ch['CNDTR']: return False
        ps, ms = 1 << (r >> 8 & 3), 1 << (r >> 10 & 3)
        if r >> 4 & 1: self.m.bus_write(ch['p'], ps, self.m.bus_read(ch['m'], ms))
        else: self.m.bus_write(ch['m'], ms, self.m.bus_read(ch['p'], ps))
        if r >> 6 & 1: ch['p'] += ps
        if r >> 7 & 1: ch['m'] += ms
        ch['CNDTR'] -= 1; f = 0
        if ch['CNDTR'] == ch['n'] // 2: f = 5
        if ch['CNDTR'] == 0:
            f |= 3
            if r >> 5 & 1: ch.update(p=ch['CPAR'], m=ch['CMAR'], CNDTR=ch['n'])
        if f: self.setb('ISR', f << 4 * c); self.irqs()
        return True

    def irqs(self):
        for c in range(6):
            r, f = self.ch[c]['CCR'], self.g('ISR') >> 4 * c
            self.m.line(f'DMA{self.n}_Channel{c + 1}', f & r & 0xE)


class Adc(Periph):
    reset = {'CR': 0x20000000, 'CFGR': 0x80000000}

    def init(self):
        super().init(); self.busy = False; self.gen = getattr(self, 'gen', 0) + 1; self.idx = 0

    def clock(self):
        cc = self.m.p['ADC12_COMMON'].g('CCR'); mode = cc >> 16 & 3
        if mode: return self.m.clk['hclk'] / (1, 2, 4)[mode - 1]
        src = self.m.p['RCC'].g('CCIPR') >> 28 & 3
        f = {1: self.m.p['RCC'].pll('P'), 2: self.m.clk['sysclk']}.get(src, 0)
        return f / (1, 2, 4, 6, 8, 10, 12, 16, 32, 64, 128, 256)[min(cc >> 18 & 15, 11)]

    def seq(self):
        n = (self.g('SQR1') & 15) + 1
        w = [(self.g(f'SQR{q}') >> 6 * k & 31) for q in (1, 2, 3, 4) for k in range(5)]
        return w[1:1 + n]

    def tconv(self, chn):
        smp = self.g('SMPR1' if chn < 10 else 'SMPR2') >> 3 * (chn % 10) & 7
        res = (12, 10, 8, 6)[self.g('CFGR') >> 3 & 3]
        os_ = 2 ** ((self.g('CFGR2') >> 2 & 7) + 1) if self.g('CFGR2') & 1 else 1
        return ((2.5, 6.5, 12.5, 24.5, 47.5, 92.5, 247.5, 640.5)[smp] + res + .5) * os_

    def write(self, reg, v):
        if reg == 'ISR': self.s('ISR', self.g('ISR') & ~v); return self.irqs()
        if reg == 'CR':
            cur = self.g('CR'); keep = v & 0x30000000
            if v >> 31 & 1:                                       # калібрування завершується миттєво
                if not cur >> 28 & 1: self.m.warn(f'{self.name}: калібрування без ADVREGEN')
                v &= ~(1 << 31)
            if v & 2: self.busy = False; self.gen += 1; self.s('CR', keep); return
            if v & 1 and not cur & 1:
                if not cur >> 28 & 1: self.m.warn(f'{self.name}: ADEN без увімкненого регулятора ADVREGEN'); return
                self.setb('ISR', 1)
            if v & 0x10: self.busy = False; self.gen += 1; v &= ~0x14; cur &= ~4
            start = v & 4 and not cur & 4
            self.s('CR', v | cur & 5 if not v & 0x10 else v)
            if start:
                if not self.g('CR') & 1: self.m.warn(f'{self.name}: ADSTART без ADEN'); self.clrb('CR', 4)
                elif not self.g('CFGR') >> 10 & 3: self.start()
            return self.irqs()
        self.s(reg, v)
        if reg == 'IER': self.irqs()

    def read(self, reg):
        if reg == 'DR': self.clrb('ISR', 4); self.irqs()
        return self.g(reg)

    TRG = {4: 'TIM3_TRGO', 9: 'TIM1_TRGO', 11: 'TIM2_TRGO', 12: 'TIM4_TRGO', 13: 'TIM6_TRGO', 14: 'TIM15_TRGO', 30: 'TIM7_TRGO'}

    def trigger(self, name):
        c = self.g('CFGR')
        if c >> 10 & 3 and self.g('CR') & 4 and self.TRG.get(c >> 5 & 31) == name and not self.busy: self.start()

    def start(self):
        f = self.clock()
        if not f: self.m.warn(f'{self.name}: не вибрано тактовий сигнал (CKMODE / ADC12SEL)'); return
        self.busy = True; self.idx = 0; self._next(f)

    def _next(self, f):
        chn = self.seq()[self.idx]; self.gen += 1
        self.m.at(self.m.t + self.tconv(chn) / f, self._done, self.gen, chn, self.m.t)

    def _done(self, gen, chn, ts):
        if gen != self.gen: return
        cf, cf2 = self.g('CFGR'), self.g('CFGR2')
        u = self.m.adc_input(self.name, chn, ts); q = lambda u: min(max(int(u / self.m.vdda * 4096), 0), 4095)
        code = q(u)
        if cf2 & 1:                                               # апаратне накопичення: N окремих перетворень, зсув з округленням
            N = 2 ** ((cf2 >> 2 & 7) + 1); sh = cf2 >> 5 & 15; T = self.tconv(chn) / N / self.clock()
            code = (sum(q(self.m.adc_input(self.name, chn, ts + k * T)) for k in range(N)) + (1 << sh >> 1)) >> sh & 0xFFFF
        code >>= 2 * (cf >> 3 & 3)
        if cf >> 15 & 1: code <<= 4 + 2 * (cf >> 3 & 3)
        self.m.samples.append((ts, self.name, chn, u, code))
        full = self.g('ISR') & 4
        if full: self.setb('ISR', 16)                             # OVR: попередній результат не прочитано
        if not full or cf >> 12 & 1: self.s('DR', code)
        self.setb('ISR', 4 | 2)
        if cf & 1: self.m.dma_request(self.name)
        self.idx += 1
        if self.idx < len(self.seq()): self._next(self.clock())
        else:
            self.setb('ISR', 8)
            if cf >> 13 & 1 and self.g('CR') & 4: self.idx = 0; self._next(self.clock())
            else:
                self.busy = False
                if not cf >> 10 & 3: self.clrb('CR', 4)
        self.irqs()

    def irqs(self): self.m.line('ADC1_2', self.g('ISR') & self.g('IER') & 0x7FF, self.name)


class AdcCommon(Periph):
    pass


class Dac(Periph):
    TRG = {1: 'TIM8_TRGO', 2: 'TIM7_TRGO', 3: 'TIM15_TRGO', 4: 'TIM2_TRGO', 5: 'TIM4_TRGO', 7: 'TIM6_TRGO', 8: 'TIM3_TRGO'}

    def write(self, reg, v):
        if reg == 'SWTRIGR':
            for c in (0, 1):
                if v >> c & 1: self.latch(c)
            return
        self.s(reg, v)
        if reg.startswith('DHR'):
            for c in (0, 1):
                if reg.endswith(f'R{c + 1}'):
                    self.s(f'DHR12R{c + 1}', {'DHR12R': v & 0xFFF, 'DHR12L': v >> 4 & 0xFFF, 'DHR8R': (v & 0xFF) << 4}[reg[:-1]])
                    if not self.g('CR') >> 16 * c + 1 & 1: self.latch(c)
            if reg == 'DHR12RD':
                for c in (0, 1): self.s(f'DHR12R{c + 1}', v >> 16 * c & 0xFFF); self.latch(c)
        if reg == 'CR':
            for c in (0, 1):
                if v >> 16 * c & 1: self.latch(c)
            self.setb('SR', (v & 1) << 11 | (v >> 16 & 1) << 27)

    def latch(self, c):
        if self.g('CR') >> 16 * c & 1:
            code = self.g(f'DHR12R{c + 1}') & 0xFFF; self.s(f'DOR{c + 1}', code)
            self.m.analog_out(('PA4', 'PA5')[c], code / 4096 * self.m.vdda)

    def trigger(self, name):
        for c in (0, 1):
            cr = self.g('CR') >> 16 * c
            if cr & 1 and cr >> 1 & 1 and self.TRG.get(cr >> 2 & 15) == name:
                self.latch(c)
                if cr >> 12 & 1: self.m.dma_request(f'{self.name}_CHANNEL{c + 1}')


class I2C(Periph):
    reset = {'ISR': 1}

    def init(self):
        super().init(); self.slave = None; self.left = 0; self.state = 'idle'; self.gen = getattr(self, 'gen', 0) + 1

    def tbit(self):
        t = self.g('TIMINGR'); n = {'I2C1': 12, 'I2C2': 14, 'I2C3': 16}[self.name]
        f = {0: self.m.clk['pclk1'], 1: self.m.clk['sysclk'], 2: 16e6}.get(self.m.p['RCC'].g('CCIPR') >> n & 3, 16e6)
        return ((t >> 28) + 1) * ((t & 0xFF) + 1 + (t >> 8 & 0xFF) + 1) / f

    def after(self, bits, fn): self.gen += 1; self.m.at(self.m.t + bits * self.tbit(), lambda g: g == self.gen and fn(), self.gen)

    def write(self, reg, v):
        if reg == 'ICR': self.clrb('ISR', v & 0x3F38); return self.irqs()
        if reg == 'ISR':
            if v & 1: self.setb('ISR', 1)
            return
        if reg == 'CR1' and not v & 1: self.s('CR1', v); self.s('ISR', 1); self.state = 'idle'; self.gen += 1; return self.irqs()
        if reg == 'TXDR':
            self.s('TXDR', v & 0xFF)
            if self.state == 'tx?': self._send(v & 0xFF)
            return
        if reg == 'CR2':
            self.s('CR2', v & ~0x6000)
            if v >> 13 & 1 and self.g('CR1') & 1: self._start(v)
            elif v >> 14 & 1: self._stop()
            elif self.state == 'reload' and v >> 16 & 0xFF: self.left = v >> 16 & 0xFF; self.clrb('ISR', 0x80); self._phase()
            return self.irqs()
        self.s(reg, v); self.irqs()

    def _start(self, v):
        self.addr = v >> 1 & 0x7F; self.rnw = v >> 10 & 1; self.left = v >> 16 & 0xFF
        self.clrb('ISR', 0x40); self.setb('ISR', 0x8000); self.state = 'addr'; t = self.m.t
        def done():
            self.slave = self.m.i2c.get((self.name, self.addr))
            ack = self.slave is not None and self.m.i2c_pins(self.name)
            self.m.i2c_log.append((t, 'S', self.addr, self.rnw, ack))
            if not ack: self.setb('ISR', 16); self._stop(); return
            getattr(self.slave, 'start', lambda r: None)(self.rnw); self._phase()
        self.after(10, done)

    def _phase(self):
        if not self.left: return self._end()
        if self.rnw: self.state = 'rx'; self.after(9, self._got)
        else: self.state = 'tx?'; self.setb('ISR', 3); self.irqs(); self.m.dma_on(self, 'TX', 14)

    def _send(self, b):
        self.state = 'tx'; self.clrb('ISR', 3); self.irqs(); t = self.m.t
        def done():
            ack = self.slave.write(b) is not False
            self.m.i2c_log.append((t, 'W', b, 0, ack)); self.left -= 1
            if not ack: self.setb('ISR', 16); return self._stop()
            self._phase()
        self.after(9, done)

    def _got(self):
        b = self.slave.read() & 0xFF; self.left -= 1; self.m.i2c_log.append((self.m.t, 'R', b, 1, self.left > 0))
        self.s('RXDR', b); self.setb('ISR', 4); self.state = 'full'; self.irqs(); self.m.dma_on(self, 'RX', 15)

    def read(self, reg):
        if reg == 'RXDR':
            self.clrb('ISR', 4); self.irqs()
            if self.state == 'full': self._phase()
        return self.g(reg)

    def _end(self):
        c = self.g('CR2')
        if c >> 24 & 1: self.state = 'reload'; self.setb('ISR', 0x80)
        elif c >> 25 & 1: self._stop()
        else: self.state = 'tc'; self.setb('ISR', 0x40)
        self.irqs()

    def _stop(self):
        def done():
            self.m.i2c_log.append((self.m.t, 'P', 0, 0, True)); self.clrb('ISR', 0x8040); self.setb('ISR', 0x21); self.state = 'idle'
            if self.slave: getattr(self.slave, 'stop', lambda: None)()
            self.irqs()
        self.state = 'stop'; self.after(1, done)

    def irqs(self):
        i, c = self.g('ISR'), self.g('CR1')
        self.m.line(f'{self.name}_EV', c & 1 and ((c >> 1 & 1 and i & 2) or (c >> 2 & 1 and i & 4) or (c >> 5 & 1 and i & 0x20) or (c >> 4 & 1 and i & 0x10) or (c >> 6 & 1 and i & 0xC0)))


class Spi(Periph):
    reset = {'CR2': 0x700, 'SR': 2}

    def init(self): super().init(); self.tx, self.rx, self.busy = [], [], False

    def fck(self): return self.m.clk['pclk2' if self.name == 'SPI1' else 'pclk1'] / 2 ** ((self.g('CR1') >> 3 & 7) + 1)
    def bits(self): return max((self.g('CR2') >> 8 & 15) + 1, 4)

    def rd(self, off, size):
        if off & ~3 == self.off['DR']:
            v = 0
            for k in range(1 if self.bits() > 8 else size if size < 4 else 2):
                if self.rx: v |= self.rx.pop(0) << 8 * k
            self.flags(); return v
        return super().rd(off, size)

    def wr(self, off, size, v):
        if off & ~3 == self.off['DR']:
            self.tx += [v & 0xFFFF] if self.bits() > 8 else [v >> 8 * k & 0xFF for k in range(min(size, 2))]
            self._go(); return self.flags()
        super().wr(off, size, v)
        if off == 0: self._go()
        self.flags()

    def write(self, reg, v):
        if reg != 'SR': self.s(reg, v)

    def _go(self):
        if self.busy or not self.tx or not self.g('CR1') >> 6 & 1: return
        if not self.g('CR1') >> 2 & 1: self.m.warn(f'{self.name}: режим веденого не моделюється'); return
        self.busy = True; b = self.tx.pop(0)
        self.m.at(self.m.t + self.bits() / self.fck(), self._done, b, self.m.t)

    def _done(self, b, t):
        r = 0xFF if self.bits() <= 8 else 0xFFFF
        for cs, dev in self.m.spi.get(self.name, []):
            if cs is None or not self.m.level(cs): r = dev.xfer(b)
        self.m.spi_log.append((t, self.name, b, r, self.fck(), self.g('CR1') & 3))
        cap = 4 if self.bits() <= 8 else 2
        if len(self.rx) < cap: self.rx.append(r)
        else: self.setb('SR', 0x40)
        self.busy = False; self._go(); self.flags()

    def flags(self):
        wide = self.bits() > 8; frxth = self.g('CR2') >> 12 & 1
        rxne = len(self.rx) >= (1 if wide or frxth else 2); txe = len(self.tx) <= (1 if wide else 2)
        n = min(len(self.rx) * (2 if wide else 1), 3); k = min(len(self.tx) * (2 if wide else 1), 3)
        self.s('SR', self.g('SR') & 0x40 | rxne | txe << 1 | self.busy << 7 | n << 9 | k << 11)
        c = self.g('CR2')
        self.m.line(self.name, (c >> 6 & 1 and rxne) or (c >> 7 & 1 and txe))
        if c & 1 and rxne: self.m.dma_request(f'{self.name}_RX')
        if c & 2 and txe and self.g('CR1') >> 6 & 1 and not getattr(self, '_in', False):
            self._in = True; self.m.dma_request(f'{self.name}_TX'); self._in = False


class Iwdg(Periph):
    reset = {'RLR': 0xFFF, 'WINR': 0xFFF}

    def init(self): super().init(); self.on = False; self.unlocked = False; self.gen = getattr(self, 'gen', 0) + 1

    def write(self, reg, v):
        if reg == 'KR':
            if v == 0xCCCC: self.on = True; self.m.p['RCC'].setb('CSR', 3)
            if v == 0x5555: self.unlocked = True
            if v in (0xAAAA, 0xCCCC): self.feed(); self.unlocked = self.unlocked and v == 0xCCCC
        elif reg in ('PR', 'RLR') and self.unlocked: self.s(reg, v)
        elif reg == 'WINR' and self.unlocked: self.s(reg, v & 0xFFF); self.feed()      # запис WINR перезавантажує лічильник (RM0440)

    def timeout(self): return 4 * 2 ** min(self.g('PR') & 7, 6) * ((self.g('RLR') & 0xFFF) + 1) / 32000

    def feed(self):
        if self.on: self.gen += 1; self.m.at(self.m.t + self.timeout(), lambda g: g == self.gen and self.m.watchdog(), self.gen)


class Cordic(Periph):
    reset = {'CSR': 0x50}

    def init(self): super().init(); self.args, self.res = [], []

    def write(self, reg, v):
        if reg == 'CSR': self.s('CSR', v & 0x7FFFFFFF); self.args = []; return
        if reg != 'WDATA': return
        c = self.g('CSR'); q = lambda x: ((x ^ 1 << 31) - (1 << 31)) / 2 ** 31
        if c >> 22 & 1: self.args = [q((v & 0xFFFF) << 16), q(v & 0xFFFF0000)]
        else: self.args.append(q(v))
        if len(self.args) < (c >> 20 & 1) + 1 and not c >> 22 & 1: return
        x = self.args[0]; y = self.args[1] if len(self.args) > 1 else 1.0; self.args = []
        fn, sc = c & 15, 2 ** (c >> 8 & 7); pi = math.pi
        R = {0: lambda: (y * math.cos(x * pi), y * math.sin(x * pi)), 1: lambda: (y * math.sin(x * pi), y * math.cos(x * pi)),
             2: lambda: (math.atan2(y, x) / pi, math.hypot(x, y)), 3: lambda: (math.hypot(x, y), math.atan2(y, x) / pi),
             4: lambda: (math.atan(x * sc) / pi / sc, 0), 9: lambda: (math.sqrt(max(x, 0)), 0)}.get(fn)
        if not R: self.m.warn(f'CORDIC: функцію {fn} не змодельовано'); return
        it = 4 * (c >> 4 & 15)                                    # похибка порядку 2^-ітерацій, як у «заліза»
        o = [max(min(round(z * 2 ** min(it, 20)) / 2 ** min(it, 20), 1 - 2 ** -31), -1) for z in R()]
        w = [int(round(z * 2 ** 31)) & 0xFFFFFFFF for z in o]
        if c >> 21 & 1: self.res = [w[0] >> 16 | w[1] & 0xFFFF0000]
        else: self.res = w[:(c >> 19 & 1) + 1]
        self.setb('CSR', 1 << 31)

    def read(self, reg):
        if reg == 'RDATA' and self.res:
            v = self.res.pop(0) if len(self.res) > 1 else self.res[0]
            if len(self.res) <= 1: self.clrb('CSR', 1 << 31)
            return v
        return self.g(reg)


CLASSES = {'RCC': RCC, 'FLASH': FlashIf, 'PWR': PWR, 'EXTI': Exti, 'IWDG': Iwdg, 'CORDIC': Cordic, 'ADC12_COMMON': AdcCommon, 'DAC1': Dac}
CLASSES |= {f'GPIO{x}': Gpio for x in 'ABCDEFG'} | {f'TIM{n}': Tim for n in (1, 2, 3, 4, 6, 7, 8, 15, 16, 17)}
CLASSES |= {n: Usart for n in ('USART1', 'USART2', 'USART3', 'UART4', 'LPUART1')} | {'DMA1': Dma, 'DMA2': Dma, 'ADC1': Adc, 'ADC2': Adc}
CLASSES |= {n: I2C for n in ('I2C1', 'I2C2', 'I2C3')} | {n: Spi for n in ('SPI1', 'SPI2', 'SPI3')}
CLASSES |= {n: Periph for n in ('SYSCFG', 'CRS', 'DBGMCU', 'RTC', 'TAMP')}
CLKNAME = {'ADC1': 'ADC12', 'ADC2': 'ADC12', 'ADC12_COMMON': 'ADC12'}
FREE = ('RCC', 'FLASH', 'EXTI', 'DBGMCU', 'IWDG', 'RTC', 'TAMP')      # без окремого біта тактування в моделі


# ====================================================================== плата
class Board:
    """МК + плата NUCLEO-G431RB: LD2 на PA5, кнопка B1 на PC13 (натиснута = 1), USART2 (PA2/PA3) — віртуальний COM-порт."""

    def __init__(self, fw, hse=24e6, vdda=VDD):
        self.fw, self.hse, self.vdda, self.t = fw, hse, vdda, 0.0
        self.warnings, self.log, self.samples, self.i2c_log, self.spi_log = [], [], [], [], []
        self.traces, self.aout, self.ext, self.volt, self.wires = {}, {}, {}, {}, {}
        self.i2c, self.spi, self.events, self.seq = {}, {}, [], itertools.count()
        self.exceptions, self.uart_tx, self.itm, self.resets, self.fault = [], {}, [], [], None
        self.sleep_time = 0.0; self._sleeping = False; self.cycles = 0; self.host = {}; self._sigpin = {}
        self.clk = {}
        self.p = {}
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_M4)
        uc.mem_map(FLASH, FLASH_SIZE); uc.mem_map(RAM, RAM_SIZE); uc.mem_map(0, FLASH_SIZE)
        uc.mem_map(0x1FFF0000, 0x10000)                             # системна пам'ять: UID, калібрувальні константи
        uc.mem_write(0x1FFF75AA, struct.pack('<H', 1655))
        for base, size in ((0x40000000, 0x30000), (0x48000000, 0x2000), (0x50000000, 0x1000), (0xE0000000, 0x1000), (0xE0001000, 0x1000), (0xE000E000, 0x1000), (0xE0040000, 0x3000)):
            uc.mmio_map(base, size, self._mmio_r, base, self._mmio_w, base)
        uc.hook_add(UC_HOOK_BLOCK, self._block); uc.hook_add(UC_HOOK_INTR, self._intr)
        uc.hook_add(UC_HOOK_MEM_INVALID, self._badmem); uc.hook_add(UC_HOOK_MEM_WRITE, self._flashw, None, FLASH, FLASH + FLASH_SIZE - 1)
        uc.mem_protect(0x1FFF0000, 0x10000, UC_PROT_READ | UC_PROT_EXEC); uc.mem_protect(0, FLASH_SIZE, UC_PROT_READ | UC_PROT_EXEC)
        uc.mem_write(FLASH, b'\xff' * FLASH_SIZE); uc.mem_write(0, b'\xff' * FLASH_SIZE)                 # стерта Flash читається як 0xFF
        for addr, data in fw.segments:
            uc.mem_write(addr, data)
            if addr < FLASH + FLASH_SIZE: uc.mem_write(addr - FLASH, data)
        self._cs = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        self._cost = {}
        for lo, n in fw.user_code():                                # інструкції ld/st у коді студента: потрібен точний момент звернення
            for i in self._cs.disasm(bytes(uc.mem_read(lo, n)), lo):
                if i.mnemonic.startswith(('ldr', 'str', 'ldm', 'stm')) and '[pc' not in i.op_str and '[sp' not in i.op_str:
                    uc.hook_add(UC_HOOK_CODE, self._code, None, i.address, i.address)
        self.sym = fw.symbols
        d = self.sym.get('HAL_Delay'); self._delay = (d[0] & ~1, (d[0] & ~1) + d[1]) if d else None
        self._gettick = self.sym['HAL_GetTick'][0] & ~1 if 'HAL_GetTick' in self.sym else None
        for n, c in CLASSES.items(): self.p[n] = c.__new__(c)
        self._map = {}
        for n, c in CLASSES.items():
            c.__init__(self.p[n], self, n)
            size = 0x400 if n != 'ADC12_COMMON' else 0x100
            if n in ('ADC1', 'ADC2'): size = 0x100
            for a in range(self.p[n].base, self.p[n].base + size, 0x100): self._map[a >> 8] = self.p[n]
        for i in range(len(CHIP['pins'])): pass
        self.ext['PC13'] = 0
        self.traces['PC13'] = [(0.0, 0)]
        self._reset_core('увімкнення живлення')

    # ------------------------------------------------ скидання
    def _reset_core(self, why):
        self.resets.append((self.t, why))
        self._sleeping = False; self._open = []
        for o in self.p.values(): o.init()
        self.dmamux = [0] * 16
        self.scs = {0xD00: 0x410FC241, 0xD14: 0x200, 0xD88: 0}; self.en = set(); self.pend = set(); self.act = []; self.lines = {}
        self.prio = {}; self.stk = [0, 0, 0]; self.stk_t = 0.0; self.stk_gen = getattr(self, 'stk_gen', 0) + 1; self.stk_flag = 0
        self.dwt = [0, 0]; self.clock_changed()
        rd = lambda a: struct.unpack('<I', self.uc.mem_read(a, 4))[0]
        self.uc.reg_write(A.UC_ARM_REG_IPSR, 0); self.uc.reg_write(A.UC_ARM_REG_CONTROL, 0); self.uc.reg_write(A.UC_ARM_REG_PRIMASK, 0)
        self.uc.reg_write(A.UC_ARM_REG_BASEPRI, 0)
        self.uc.reg_write(A.UC_ARM_REG_SP, rd(FLASH)); self.pc = rd(FLASH + 4) | 1; self.uc.reg_write(A.UC_ARM_REG_LR, 0xFFFFFFFF)
        for pin in CHIP['pins']: self.pin_update(pin)

    def _soft_reset(self):
        self._reset_core('програмне скидання (SYSRESETREQ)'); self.p['RCC'].setb('CSR', 1 << 28)

    def watchdog(self):
        self._wdt = True; self._kick()

    # ------------------------------------------------ час і події
    def at(self, t, fn, *a): heapq.heappush(self.events, (max(t, self.t), next(self.seq), fn, a)); self.tnext = min(getattr(self, 'tnext', INF), t)
    def _kick(self): self.tnext = -1.0

    def clock_changed(self):
        if 'RCC' not in self.p or not hasattr(self.p['RCC'], 'r'): return
        for o in self.p.values():
            if isinstance(o, Tim) and o.on: o.sync()
        v = self._stk_val() if self.clk else 0
        self.clk = self.p['RCC'].clocks(); self.T = 1 / self.clk['hclk']
        if self.stk[0] & 1: self._stk_start(v or self.stk[1])
        for o in self.p.values():
            if isinstance(o, Tim) and o.on: o.schedule()

    def warn(self, s):
        if s not in [w for _, w in self.warnings]: self.warnings.append((self.t, s))

    def run(self, ms=None, us=None, s=None, max_cycles=60_000_000):
        """Виконати прошивку протягом заданого модельного часу."""
        end = self.t + (ms or 0) * 1e-3 + (us or 0) * 1e-6 + (s or 0)
        c0 = self.cycles; self.err = None
        self._limit = c0 + max_cycles
        while self.t < end - 1e-12 and not self.fault:
            while self.events and self.events[0][0] <= self.t + 1e-13:
                te, _, fn, a = heapq.heappop(self.events); now = self.t
                self.t = min(te, now); fn(*a); self.t = max(now, self.t); self._polls = 0      # подія має власний час, навіть якщо ядро вже закінчило довший блок команд
            if getattr(self, '_wdt', False): self._wdt = False; self._reset_core('сторожовий таймер IWDG'); self.p['RCC'].setb('CSR', 1 << 29); continue
            if self._take(): self._sleeping = False
            nxt = min(self.events[0][0] if self.events else INF, end)
            if self._sleeping:
                self.sleep_time += nxt - self.t; self.t = nxt; continue
            self.tnext = nxt; self._stopped = False; self._exc = None; pc0 = self.pc
            try: self.uc.emu_start(self.pc, 0xFFFFFFFE)
            except UcError as e: self._bad = self._bad or f'UcError: {e}'
            if self.err: raise self.err
            self.pc = self.uc.reg_read(A.UC_ARM_REG_PC) | 1
            if self._bad: self._hard(self._bad); self._bad = None
            elif self._exc is not None: self._handle(self._exc)
            elif not self._stopped:
                op = struct.unpack('<H', self.uc.mem_read((self.pc & ~1) - 2, 2))[0]
                if op in (0xBF30, 0xBF20): self._sleeping = not (op == 0xBF20 and self.pend)
            if self.cycles > self._limit: raise SimError(f'виконано понад {max_cycles/1e6:.0f} млн тактів: скоротіть час моделювання або знизьте частоту ядра')
        return self

    _bad = None; _cb = 0

    def _block(self, uc, addr, size, _):
        try:
            if self.t >= self.tnext: self._stopped = True; uc.emu_stop(); return
            if self.masked and self.pend and self._best() is not None: self._stopped = True; uc.emu_stop(); return
            c = self._cost.get((addr, size))
            if c is None: c = self._cost[addr, size] = self._cycles(addr, size)
            if addr == self._gettick and self._delay and self._delay[0] <= uc.reg_read(A.UC_ARM_REG_LR) & ~1 < self._delay[1]:
                # HAL_Delay лише опитує uwTick: якщо той не змінився від попереднього виклику, перескакуємо до наступної події
                v = bytes(uc.mem_read(self.sym['uwTick'][0], 4)); same = v == self._tickv; self._tickv = v
                if same: self.t = max(self.t, self.tnext); return
            if self._delay and addr == self._delay[0]: self._tickv = None      # початок нової затримки
            if addr == self._gettick:
                # Головний цикл, що лише опитує HAL_GetTick(): якщо 12 викликів поспіль не було ні записів у периферію, ні подій,
                # решту часу до наступної події програма провела б так само, тому її можна пропустити.
                self._polls += 1
                if self._polls > 12 * self._pollsites(uc): self._polls = 0; self.sleepless += max(self.tnext - self.t, 0); self.t = max(self.t, self.tnext); return
            self.cycles += c; self.t += c * self.T; self._cur = addr; self._curc = c
            if self.cycles > self._limit: self._stopped = True; uc.emu_stop()
        except Exception as e: self.err = e; uc.emu_stop()

    def _cycles(self, addr, size):
        """Наближена тривалість базового блока, такти (Cortex-M4, 0 тактів очікування)."""
        n = 0
        for i in self._cs.disasm(bytes(self.uc.mem_read(addr, size)), addr):
            m = i.mnemonic.split('.')[0]
            if m.startswith(('ldm', 'stm', 'push', 'pop', 'vpush', 'vpop')): n += 1 + i.op_str.count(',') + ('pc' in i.op_str) * 3
            elif m.startswith(('ldrd', 'strd')): n += 3
            elif m.startswith(('ldr', 'vldr')): n += 2
            elif m.startswith(('str', 'vstr')): n += 1
            elif m.startswith(('sdiv', 'udiv')): n += 7
            elif m.startswith(('vdiv', 'vsqrt')): n += 14
            elif m.startswith(('vmla', 'vmls', 'vfma', 'vfms')): n += 3
            elif m in ('b', 'bl', 'bx', 'blx', 'cbz', 'cbnz') or (m[0] == 'b' and m[1:] in ('eq', 'ne', 'hs', 'lo', 'mi', 'pl', 'vs', 'vc', 'hi', 'ls', 'ge', 'lt', 'gt', 'le')): n += 2
            else: n += 1
        return max(n, 1)

    # ------------------------------------------------ винятки
    def _intr(self, uc, n, _): self._exc = n; self._stopped = True; uc.emu_stop()

    def _badmem(self, uc, typ, addr, size, val, _):
        kind = {19: 'читання', 20: 'запис', 21: 'виконання коду', 22: 'запис', 23: 'читання', 24: 'виконання коду'}.get(typ, 'доступ')
        self._bad = f'{kind} за недійсною адресою 0x{addr:08X}'; self._badaddr = addr
        return False

    def _flashw(self, uc, typ, addr, size, val, _):
        """Звичайний запис не змінює Flash: попереджаємо й відновлюємо вміст."""
        old = bytes(uc.mem_read(addr, size)); self.warn(f'запис за адресою Flash 0x{addr:08X}: без процедури програмування вміст не змінюється')
        self.at(self.t, lambda: uc.mem_write(addr, old)); self._kick()

    def _handle(self, n):
        if n == 2: self._enter(11)                                # SVC
        elif n == 8 or self.pc >= 0xF0000000: self._return(self.pc | 1 if n == 8 else self.pc)
        elif n == 7: self._hard(f'інструкція BKPT за адресою 0x{self.pc & ~1:08X} (зневаджувач не під\'єднано)')
        elif n in (3, 4): self._hard(getattr(self, '_bad') or f'помилка доступу до пам\'яті (PC = 0x{self.pc & ~1:08X})')
        else: self._hard(f'недійсна інструкція за адресою 0x{self.pc & ~1:08X}')

    def _hard(self, why):
        pc = self.pc & ~1
        self.fault = None
        if any(e == 3 for e in self.act): self.fault = why; self.log.append((self.t, 'LOCKUP: ' + why)); return
        mem = 'адресою 0x' in why and 'інструкц' not in why
        self.scs[0xD28] = 0x8200 if mem else 0x10000              # CFSR: PRECISERR + BFARVALID або UNDEFINSTR
        if mem: self.scs[0xD38] = self._badaddr
        self.scs[0xD2C] = 1 << 30
        self.log.append((self.t, f'HardFault: {why}; PC = 0x{pc:08X} ({self.fw.where(pc)})'))
        self._enter(3)

    def line(self, irq, on, src=None):
        """Рівень запиту переривання від периферії."""
        n = CHIP['irq'].get(irq)
        if n is None: return
        n += 16; s = self.lines.setdefault(n, set()); k = src or irq
        if on:
            if not s and n not in self.act: self.pend.add(n); self._kick_irq(n)
            s.add(k)
        else: s.discard(k)

    masked = False
    def _kick_irq(self, n):
        if n in self.en or n < 16: self._kick(); self.masked = True

    def _group(self, n):
        if n in (1, 2, 3): return n - 4
        g = self.scs.get(0xD0C, 0) >> 8 & 7; p = self.prio.get(n, 0)
        return p >> (g + 1)

    def _best(self):
        c = [n for n in self.pend if n in self.en or n < 16]
        if not c: return None
        n = min(c, key=lambda x: (self._group(x), self.prio.get(x, 0) if x > 3 else x - 4, x))
        pr = self._group(n)
        if self.act and pr >= min(self._group(a) for a in self.act): return None
        if n > 3:
            if self.uc.reg_read(A.UC_ARM_REG_PRIMASK) & 1: return None
            b = self.uc.reg_read(A.UC_ARM_REG_BASEPRI) & 0xFF
            if b and self.prio.get(n, 0) >= b: return None
        return n

    def _take(self):
        self.masked = bool(self.pend)
        if not self.pend: return False
        n = self._best()
        if n is None:
            w = [x for x in self.pend if x in self.en or x < 16]
            return bool(w) and self._sleeping and bool(self.uc.reg_read(A.UC_ARM_REG_PRIMASK) & 1)
        self.pend.discard(n); self._enter(n); return True

    def _enter(self, n):
        uc = self.uc; ctl = uc.reg_read(A.UC_ARM_REG_CONTROL); sp = uc.reg_read(A.UC_ARM_REG_SP)
        thread = not self.act; psp = thread and ctl >> 1 & 1; fp = ctl >> 2 & 1
        frame = list(uc.reg_read_batch(_G)) + [self.pc & ~1, uc.reg_read(A.UC_ARM_REG_XPSR) | 1 << 24]
        if fp: frame += [uc.reg_read(r) for r in _S] + [uc.reg_read(A.UC_ARM_REG_FPSCR), 0]
        new = sp - 4 * len(frame)
        if new & 4: new -= 4; frame[7] |= 1 << 9
        try: uc.mem_write(new, struct.pack(f'<{len(frame)}I', *[x & 0xFFFFFFFF for x in frame]))
        except UcError: self.fault = f'переповнення стека: SP = 0x{new:08X}'; self.log.append((self.t, self.fault)); return
        if psp: uc.reg_write(A.UC_ARM_REG_PSP, new); uc.reg_write(A.UC_ARM_REG_CONTROL, ctl & ~6)
        else: uc.reg_write(A.UC_ARM_REG_SP, new); uc.reg_write(A.UC_ARM_REG_CONTROL, ctl & ~4)
        lr = (0xFFFFFFFD if psp else 0xFFFFFFF9 if thread else 0xFFFFFFF1) & ~(0x10 if fp else 0)
        uc.reg_write(A.UC_ARM_REG_LR, lr); uc.reg_write(A.UC_ARM_REG_XPSR, n | 1 << 24); uc.reg_write(A.UC_ARM_REG_IPSR, n)
        self.act.append(n); self.t += 12 * self.T; self.cycles += 12
        self.exceptions.append([self.t, None, exc_name(n), len(self.act)])
        self._open = getattr(self, '_open', []); self._open.append(self.exceptions[-1])
        vt = self.scs.get(0xD08, 0) or FLASH
        self.pc = struct.unpack('<I', uc.mem_read(vt + 4 * n, 4))[0]
        if n >= 16 and n not in self.lines: self.lines[n] = set()

    def _return(self, exc):
        uc = self.uc; n = self.act.pop(); self.t += 10 * self.T; self.cycles += 10
        if self._open: self._open.pop()[1] = self.t
        exc &= 0xFF; psp = exc & 4; fp = not exc & 0x10
        ctl = uc.reg_read(A.UC_ARM_REG_CONTROL) & 1
        sp = uc.reg_read(A.UC_ARM_REG_PSP) if psp else uc.reg_read(A.UC_ARM_REG_SP)
        k = 26 if fp else 8
        f = struct.unpack(f'<{k}I', uc.mem_read(sp, 4 * k)); sp += 4 * k + (4 if f[7] >> 9 & 1 else 0)
        prev = self.act[-1] if self.act else 0
        uc.reg_write(A.UC_ARM_REG_XPSR, f[7] & ~0x3FF | prev | 1 << 24); uc.reg_write(A.UC_ARM_REG_IPSR, prev)
        if psp: uc.reg_write(A.UC_ARM_REG_PSP, sp); uc.reg_write(A.UC_ARM_REG_CONTROL, ctl | 2)
        else: uc.reg_write(A.UC_ARM_REG_SP, sp); uc.reg_write(A.UC_ARM_REG_CONTROL, ctl)
        for r, v in zip(_G, f): uc.reg_write(r, v)
        if fp:
            for r, v in zip(_S, f[8:24]): uc.reg_write(r, v)
            uc.reg_write(A.UC_ARM_REG_FPSCR, f[24]); uc.reg_write(A.UC_ARM_REG_CONTROL, uc.reg_read(A.UC_ARM_REG_CONTROL) | 4)
        self.pc = f[6] | 1
        if self.lines.get(n): self.pend.add(n)                    # запит так і не зняли → обробник викликається знову

    # ------------------------------------------------ шина
    def _find(self, a):
        o = self._map.get(a >> 8)
        if o is None:
            if 0x40020800 <= a < 0x40020C00: return 'mux', a - 0x40020800
            self.warn(f'звернення до периферії, якої немає в моделі: 0x{a:08X}'); return None, 0
        if o.name not in FREE:
            c = CHIP['clk'].get(CLKNAME.get(o.name, o.name))
            if c and not self.p['RCC'].g(c[0]) >> c[1] & 1:
                self.warn(f'{o.name}: звернення без увімкненого тактування (RCC->{c[0]}, біт {c[1]})'); return None, 0
        return o, a - o.base

    def bus_read(self, a, size):
        if a >= 0xE0000000: return self._core_r(a, size)
        if a < 0x40000000: return int.from_bytes(self.uc.mem_read(a, size), 'little')
        o, off = self._find(a)
        if o == 'mux': return self.dmamux[off // 4] if off < 64 else 0
        return o.rd(off, size) if o else 0

    def bus_write(self, a, size, v):
        if a >= 0xE0000000: return self._core_w(a, size, v)
        if a < 0x40000000: self.uc.mem_write(a, (v & (1 << 8 * size) - 1).to_bytes(size, 'little')); return
        o, off = self._find(a)
        if o == 'mux':
            if off < 64: self.dmamux[off // 4] = v
        elif o: o.wr(off, size, v)

    _cur = 0; _curc = 0; _pc = 0; _polls = 0; sleepless = 0.0; _tickv = None
    def _pollsites(self, uc):
        """Скільки різних місць програми викликають HAL_GetTick (щоб цикл із кількома задачами встиг пройти повністю)."""
        self._sites = getattr(self, '_sites', set()); self._sites.add(uc.reg_read(A.UC_ARM_REG_LR)); return len(self._sites)

    def _code(self, uc, addr, size, _): self._pc = addr

    def _rest(self):
        """Скільки тактів блока ще не минуло на момент поточного звернення (вартість блока додано наперед)."""
        k = (self._cur, self._pc - self._cur)                      # _pc відстежується лише в коді студента, не в HAL
        if not 0 <= k[1] < 1024: return 0
        c = self._cost.get(k)
        if c is None: c = self._cost[k] = self._cycles(*k) if k[1] else 0
        return max(self._curc - c, 0)

    def _mmio_r(self, uc, off, size, base):
        n = self._rest(); d = n * self.T; self.t -= d; self.cycles -= n
        try: return self.bus_read(base + off, size) & 0xFFFFFFFF
        except Exception as e: self.err = e; uc.emu_stop(); return 0
        finally: self.t += d; self.cycles += n

    def _mmio_w(self, uc, off, size, v, base):
        n = self._rest(); d = n * self.T; self.t -= d; self.cycles -= n
        self._polls = 0
        try: self.bus_write(base + off, size, v)
        except Exception as e: self.err = e; uc.emu_stop()
        finally: self.t += d; self.cycles += n

    # ------------------------------------------------ ядро: SysTick, NVIC, SCB, DWT, ITM
    def _stk_val(self):
        if not self.stk[0] & 1 or not self.stk[1]: return self.stk[2]
        n = int((self.t - self.stk_t) / (self.T * (1 if self.stk[0] & 4 else 8)) + 1e-6); P = self.stk[1] + 1
        if n >= (self.stk_n0 or P): self.stk_flag = 1 if not hasattr(self, 'stk_seen') or n // P != self.stk_seen else self.stk_flag
        return (self.stk_n0 - n) % P

    stk_n0 = 0
    def _stk_start(self, v0):
        self.stk_t = self.t; self.stk_n0 = v0; self.stk_gen += 1
        if self.stk[0] & 1 and self.stk[1]:
            T = self.T * (1 if self.stk[0] & 4 else 8); self.at(self.t + (v0 or self.stk[1] + 1) * T, self._stk_tick, self.stk_gen)      # з нуля лічильник спершу перезавантажується, без запиту

    def _stk_tick(self, gen):
        if gen != self.stk_gen: return
        self.stk_flag = 1; T = self.T * (1 if self.stk[0] & 4 else 8)
        self.stk_n0 = 0
        self.stk_t = self.t
        self.at(self.t + (self.stk[1] + 1) * T, self._stk_tick, gen)
        if self.stk[0] & 2: self.pend.add(15); self._kick(); self.masked = True

    def _core_r(self, a, size):
        o = a - 0xE000E000
        if a < 0xE0001000: return int(a < 0xE0000100 or a in (0xE0000E00, 0xE0000E80))   # ITM: порт готовий, TER і TCR увімкнув зневаджувач
        if a < 0xE0002000:
            return (self.dwt[0] if a & 0xFFF == 0 else (self.cycles - self.dwt[1]) & 0xFFFFFFFF if a & 0xFFF == 4 and self.dwt[0] & 1 else 0)
        if a >= 0xE0040000: return 0x20036468 if a == 0xE0042000 else 0
        if o == 0x10: v = self.stk[0] | self.stk_flag << 16; self.stk_flag = 0; return v
        if o == 0x14: return self.stk[1]
        if o == 0x18: return self._stk_val()
        if 0x100 <= o < 0x120: k = 32 * (o >> 2 & 7); return sum(1 << n - 16 - k for n in self.en if k <= n - 16 < k + 32)
        if 0x180 <= o < 0x1A0: return self._core_r(a - 0x80, 4)
        if 0x200 <= o < 0x220 or 0x280 <= o < 0x2A0: k = 32 * (o >> 2 & 7); return sum(1 << n - 16 - k for n in self.pend if k <= n - 16 < k + 32)
        if 0x300 <= o < 0x320: k = 32 * (o >> 2 & 7); return sum(1 << n - 16 - k for n in self.act if k <= n - 16 < k + 32)
        if 0x400 <= o < 0x4F0: return sum(self.prio.get(o - 0x400 + 16 + i, 0) << 8 * i for i in range(size))
        if 0xD18 <= o < 0xD24: return sum(self.prio.get(o - 0xD18 + 4 + i, 0) << 8 * i for i in range(size))
        if o & ~3 == 0xD04:
            v = (self.act[-1] if self.act else 0) | (14 in self.pend) << 28 | (15 in self.pend) << 26
        else: v = self.scs.get(o & ~3, 0)
        if o == 0xD0C: v = v & 0xFFFF | 0xFA050000
        return v >> 8 * (o & 3)

    def _core_w(self, a, size, v):
        o = a - 0xE000E000
        if a < 0xE0001000:
            if a < 0xE0000100: self.itm.append((self.t, a >> 2 & 31, (v & (1 << 8 * size) - 1).to_bytes(size, 'little')))
            return
        if a < 0xE0002000:
            if a & 0xFFF == 0: self.dwt[0] = v
            elif a & 0xFFF == 4: self.dwt[1] = self.cycles - v
            return
        if a >= 0xE0040000: return
        if o == 0x10:
            start = v & 1 and not self.stk[0] & 1; cur = self._stk_val(); self.stk[0] = v & 7
            if start: self._stk_start(self.stk[2])
            elif not v & 1: self.stk[2] = cur; self.stk_gen += 1
        elif o == 0x14: self.stk[1] = v & 0xFFFFFF
        elif o == 0x18: self.stk[2] = 0; self.stk_flag = 0; self._stk_start(0) if self.stk[0] & 1 else None
        elif 0x100 <= o < 0x120:
            for i in range(32):
                if v >> i & 1: self.en.add(32 * (o >> 2 & 7) + i + 16)
            if self.pend: self._kick()
        elif 0x180 <= o < 0x1A0: self.en -= {32 * (o >> 2 & 7) + i + 16 for i in range(32) if v >> i & 1}
        elif 0x200 <= o < 0x220: self.pend |= {32 * (o >> 2 & 7) + i + 16 for i in range(32) if v >> i & 1}; self._kick()
        elif 0x280 <= o < 0x2A0: self.pend -= {32 * (o >> 2 & 7) + i + 16 for i in range(32) if v >> i & 1}
        elif 0x400 <= o < 0x4F0 or 0xD18 <= o < 0xD24:
            b = o - 0x400 + 16 if o < 0x4F0 else o - 0xD18 + 4
            for i in range(size): self.prio[b + i] = v >> 8 * i & 0xF0           # реалізовано лише 4 старші біти
        elif o == 0xD04:
            if v >> 28 & 1: self.pend.add(14); self._kick()
            if v >> 27 & 1: self.pend.discard(14)
            if v >> 26 & 1: self.pend.add(15); self._kick()
        elif o == 0xD0C:
            if v >> 16 == 0x5FA:
                self.scs[o] = v & 0x700
                if v & 4: self.at(self.t, lambda: self._soft_reset()); self._kick()
        elif o in (0xD28, 0xD2C): self.scs[o] = self.scs.get(o, 0) & ~v
        elif o == 0xF00: self.pend.add((v & 0x1FF) + 16); self._kick()
        else: self.scs[o & ~3] = v
        if self.pend: self.masked = True

    # ------------------------------------------------ виводи
    def _sig(self, pin):
        g = self.p['GPIO' + pin[1]]; i = int(pin[2:])
        return CHIP['pins'][pin]['af'].get(g.af(i), []) if g.mode(i) == 2 else []

    def level(self, pin):
        g = self.p['GPIO' + pin[1]]; i = int(pin[2:]); mode = g.mode(i)
        od = g.g('OTYPER') >> i & 1; v = None
        if mode == 1: v = g.g('ODR') >> i & 1
        elif mode == 2:
            for s in self._sig(pin):
                o = self._sig_out(s)
                if o is not None: v = o
        if v is not None and not (od and v): return v
        if pin in self.wires: return self.level(self.wires[pin])
        if pin in self.ext and self.ext[pin] is not None: return self.ext[pin]
        return 1 if g.g('PUPDR') >> 2 * i & 3 == 1 else 0

    def _sig_out(self, s):
        if s.startswith('TIM') and '_CH' in s: return self._dt.get(s, self.p[s.split('_')[0]].out(s))
        if s.endswith('_TX') and s[:-3] in self.p: return self._txl.get(s, 1)
        return None

    _dt = {}; _txl = {}

    def signal(self, s):
        """Вихід периферії міг змінитися → оновити вивід, на який його виведено."""
        if '_CH' in s and s.split('_')[0] in ('TIM1', 'TIM8', 'TIM15', 'TIM16', 'TIM17'):       # мертвий час: фронт 0→1 затримується
            t = self.p[s.split('_')[0]]; new = t.out(s); dt = t.deadtime()
            en = t.g('CCER') >> 4 * (int(s.split('_CH')[1][0]) - 1) & 5
            if '_dt' not in self.__dict__: self._dt = {}; self._raw = {}
            if dt and en == 5:
                if self._raw.get(s) != new:
                    self._raw[s] = new
                    if new:
                        self._dt[s] = 0
                        def rise(s=s, t=t):
                            if self._raw.get(s): self._dt[s] = 1; self._sigupd(s)
                        self.at(self.t + dt, rise)
                    else: self._dt[s] = new
            else: self._dt.pop(s, None)
        self._sigupd(s)

    def _sigupd(self, s):
        for pin in PINS_OF.get(s, ()):
            if s in self._sig(pin): self.pin_update(pin)

    def sig_level(self, s):
        for pin in PINS_OF.get(s, ()):
            if s in self._sig(pin): return self.level(pin)
        return 0

    def pin_update(self, pin):
        if pin not in CHIP['pins']: return
        v = self.level(pin); tr = self.traces.setdefault(pin, [])
        if tr and tr[-1][1] == v: return
        edge = bool(tr); tr.append((self.t, v))
        if not edge: return
        if self.p['EXTI'].g('IMR1'): self.p['EXTI'].edge(pin, v)
        for s in self._sig(pin):
            if s.startswith('TIM') and '_CH' in s and s[-1] != 'N':
                n, c = s.split('_CH'); self.p[n].edge(int(c) - 1, v)
        for a, b in self.wires.items():
            if b == pin: self.pin_update(a)

    def drive(self, pin, v, t=None):
        """Подати на вивід зовнішній рівень 0/1 (None — від'єднати)."""
        if t is not None and t > self.t: self.at(t, self.drive, pin, v); return self
        self.ext[pin] = v; self.pin_update(pin); return self

    def press(self, t=None, dur=0.05, pin='PC13', bounce=0, active=1):
        """Натиснути кнопку на dur секунд; bounce — кількість імпульсів брязкоту контактів (кожен триває до 1,3 мс)."""
        t = self.t if t is None else t
        for t0, v in ((t, active), (t + dur, 1 - active)):
            for k in range(bounce):
                self.drive(pin, v, t0 + k * 1.3e-3); self.drive(pin, 1 - v, t0 + k * 1.3e-3 + (0.7e-3, 0.25e-3, 1.05e-3)[k % 3])
            self.drive(pin, v, t0 + bounce * 1.3e-3)
        return self

    def square(self, pin, f, duty=0.5, t=None, n=None, t_end=None):
        """Подати на вивід прямокутні імпульси частотою f (зовнішній генератор)."""
        t = self.t if t is None else t
        def step(k):
            t0 = t + k / f
            if (n and k >= n) or (t_end and t0 >= t_end): return
            self.drive(pin, 1, t0); self.drive(pin, 0, t0 + duty / f); self.at(t0 + 1 / f - 1e-9, step, k + 1)
        self.drive(pin, 0); step(0); return self

    def wire(self, a, b):
        """З'єднати перемичкою: вхід a повторює вихід b."""
        self.wires[a] = b; self.pin_update(a); return self

    # ------------------------------------------------ аналогові сигнали
    def analog(self, pin, u):
        """Напруга на аналоговому вході: число (В) або функція часу u(t)."""
        self.volt[pin] = u; return self

    def analog_out(self, pin, u): self.aout.setdefault(pin, []).append((self.t, u))

    def adc_input(self, adc, chn, t):
        if chn == 0 or chn > 15:
            return {16: 0.76, 17: self.vdda / 3, 18: 1.212}.get(chn, 0.0)      # датчик температури (≈30 °C), VBAT/3, VREFINT
        for pin, d in CHIP['pins'].items():
            if f'{adc}_IN{chn}' in d['sig']:
                if self.p['GPIO' + pin[1]].mode(int(pin[2:])) != 3: self.warn(f'{adc}: вивід {pin} не переведено в аналоговий режим')
                u = self.volt.get(pin)
                if u is None and pin in self.aout: u = self.aout[pin][-1][1]
                if u is None: self.warn(f'{adc}: вхід {pin} (канал {chn}) не під\'єднано'); return 0.0
                return u(t) if callable(u) else u
        return 0.0

    # ------------------------------------------------ DMA і тригери
    def dma_request(self, name):
        rid = CHIP['dma'].get(name)
        if rid is None: return
        for d in ('DMA1', 'DMA2'):
            for c in range(6):
                if self.p[d].ch[c]['CCR'] & 1 and self.p[d].request(c) == rid and not self.p[d].ch[c]['CCR'] >> 14 & 1:
                    if not self.p['RCC'].g('AHB1ENR') >> 2 & 1: self.warn('DMAMUX1: тактування вимкнено, запити не доходять до DMA'); return
                    self.p[d].xfer(c)

    def dma_kick(self, rid):
        """Канал щойно ввімкнули: джерело з рівневим запитом (TXE) одразу починає передавання."""
        name = next((n for n, v in CHIP['dma'].items() if v == rid), '')
        o = self.p.get(name.rsplit('_', 1)[0])
        if isinstance(o, Usart) and name.endswith('_TX'): o.dma()
        elif isinstance(o, Spi): o.flags()
        elif isinstance(o, I2C): self.dma_on(o, name[-2:], 14 if name.endswith('TX') else 15)

    def dma_on(self, o, d, bit):
        if o.g('CR1') >> bit & 1 and ((d == 'TX' and o.state == 'tx?') or (d == 'RX' and o.state == 'full')): self.dma_request(f'{o.name}_{d}')

    def trigger(self, name):
        for n in ('ADC1', 'ADC2', 'DAC1'): self.p[n].trigger(name)

    # ------------------------------------------------ UART, I²C, SPI
    def uart_frame(self, u, t, bits, baud):
        pins = [p for p in PINS_OF.get(f'{u.name}_TX', ()) if f'{u.name}_TX' in self._sig(p)]
        if not pins: self.warn(f'{u.name}: вивід TX не налаштовано (альтернативна функція)')
        for p in pins:
            for i, b in enumerate(bits): self.at(t + i / baud, self._txlevel, u.name, b)
        host = self.host.get(u.name, 115200)
        s = [bits[min(int((k + .5) * baud / host), 9)] for k in range(10)]          # комп'ютер теж відбирає біти зі своєю швидкістю
        if pins: self.uart_tx.setdefault(u.name, []).append((t, sum(x << i for i, x in enumerate(s[1:9])), bits))

    def _txlevel(self, name, b):
        if '_txl' not in self.__dict__: self._txl = {}
        self._txl[f'{name}_TX'] = b; self._sigupd(f'{name}_TX')

    def uart_host(self, baud, uart='USART2'):
        """Швидкість терміналу на боці комп'ютера (типово 115200)."""
        self.host[uart] = baud; return self

    def uart_send(self, data, t=None, uart='USART2', gap=0.0):
        """Комп'ютер надсилає байти (або рядок) на вхід RX, починаючи з моменту t."""
        if isinstance(data, str): data = data.encode('utf-8')
        t = self.t if t is None else t; b = self.host.get(uart, 115200)
        t = max(t, getattr(self, '_rxend', {}).get(uart, 0))
        for x in data:
            bits = [0] + [x >> i & 1 for i in range(8)] + [1, 1]
            self.at(t + 9.5 / b, self._rx, uart, bits, b); t += 10 / b + gap
        self._rxend = getattr(self, '_rxend', {}); self._rxend[uart] = t
        return self

    def _rx(self, uart, bits, b):
        if not [p for p in PINS_OF.get(f'{uart}_RX', ()) if f'{uart}_RX' in self._sig(p)]: self.warn(f'{uart}: вивід RX не налаштовано (альтернативна функція)'); return
        self.p[uart].receive(bits, b)

    def uart_bytes(self, uart='USART2'): return bytes(b for _, b, _ in self.uart_tx.get(uart, []))
    def itm_text(self, port=0): return b''.join(b for _, p, b in self.itm if p == port).decode('utf-8', 'replace')
    def uart_text(self, uart='USART2'): return self.uart_bytes(uart).decode('utf-8', 'replace').replace('\r\n', '\n')

    def i2c_attach(self, dev, addr, bus='I2C1'):
        """Під'єднати ведений пристрій: об'єкт з методами write(byte) і read(); start(rnw), stop() — за потреби."""
        self.i2c[bus, addr] = dev; return self

    def i2c_pins(self, bus):
        ok = all(any(f'{bus}_{s}' in self._sig(p) and self.p['GPIO' + p[1]].g('OTYPER') >> int(p[2:]) & 1 for p in PINS_OF.get(f'{bus}_{s}', ())) for s in ('SCL', 'SDA'))
        if not ok: self.warn(f'{bus}: SCL/SDA мають бути в альтернативній функції з відкритим стоком')
        return ok

    def spi_attach(self, dev, cs=None, bus='SPI1'):
        """Під'єднати ведений пристрій: об'єкт з методом xfer(byte) -> byte; cs — вивід вибору (активний 0)."""
        self.spi.setdefault(bus, []).append((cs, dev)); return self

    # ------------------------------------------------ спостереження
    def trace(self, pin):
        """Осцилограма виводу: [(час, рівень), …] — моменти зміни рівня."""
        return list(self.traces.get(pin, []))

    def edges(self, pin, rising=True, t0=0.0):
        tr = self.traces.get(pin, []); return [t for t, v in tr[1:] if v == int(rising) and t >= t0]

    def freq(self, pin, t0=0.0):
        e = self.edges(pin, t0=t0); return (len(e) - 1) / (e[-1] - e[0]) if len(e) > 1 else 0.0

    def duty(self, pin, t0=0.0):
        """Коефіцієнт заповнення за цілим числом періодів після t0."""
        e = self.edges(pin, t0=t0)
        if len(e) < 2: return float(self.level(pin))
        f = [t for t in self.edges(pin, rising=False) if e[0] < t <= e[-1]]
        return (sum(f) - sum(e[:len(f)])) / (e[-1] - e[0])

    def reg(self, name):
        """Значення регістра: reg('TIM2.ARR')."""
        p, r = name.replace('->', '.').split('.'); o = self.p[p]
        if isinstance(o, Tim) and r in ('CNT', 'CR1'): return o.read(r)
        return o.read(r) if p.startswith('GPIO') else o.g(r)

    def bits(self, name):
        """Ненульові поля регістра: {'MODE5': 1, …}."""
        p, r = name.replace('->', '.').split('.'); v = self.reg(name); t = CHIP['periph'][p]['type']
        k = f'{t}_{r}_'
        return {n[len(k):]: v >> b & (1 << w) - 1 for n, (b, w) in CHIP['fields'].items() if n.startswith(k) and v >> b & (1 << w) - 1}

    def mem(self, addr, n): return bytes(self.uc.mem_read(addr, n))

    def var(self, name, fmt=None, count=None):
        """Значення глобальної змінної: тип береться з налагоджувальної інформації ELF.
        fmt — код struct ('I', 'h', 'f' …) і count — кількість елементів, якщо тип треба задати вручну."""
        a, size = self.sym[name]; f, dims = self.fw.vtype(name)
        f = fmt or f or {1: 'B', 2: 'H', 4: 'I', 8: 'Q'}.get(size, 'B'); n = count or max(size // struct.calcsize(f), 1)
        v = struct.unpack(f'<{n}{f}', self.mem(a, n * struct.calcsize(f)))
        return v[0] if n == 1 and not dims else list(v)

    def cpu_load(self): return 1 - self.sleep_time / self.t if self.t else 1.0


PINS_OF = {}
for _p, _d in CHIP['pins'].items():
    for _l in _d['af'].values():
        for _s in _l:
            if _p not in PINS_OF.setdefault(_s, []): PINS_OF[_s].append(_p)

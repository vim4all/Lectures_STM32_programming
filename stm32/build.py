"""Збирання прошивки для STM32G431RB з комірки зошита: GCC (arm-none-eabi) з тими самими прапорцями, що й у firmware/."""
import concurrent.futures as cf, hashlib, os, re, shutil, subprocess, tempfile
from elftools.elf.elffile import ELFFile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW = os.path.join(ROOT, 'firmware')
CPU = ['-mcpu=cortex-m4', '-mthumb', '-mfpu=fpv4-sp-d16', '-mfloat-abi=hard']
HALD = f'{FW}/Drivers/STM32G4xx_HAL_Driver'
INC = [f'-I{d}' for d in (f'{FW}/Core/Inc', f'{HALD}/Inc', f'{HALD}/Inc/Legacy', f'{FW}/Drivers/CMSIS/Device/ST/STM32G4xx/Include', f'{FW}/Drivers/CMSIS/Include')]
MODULES = ('ADC', 'TIM', 'SPI', 'I2C', 'DAC', 'IWDG', 'CORDIC')
DEF = ['-DSTM32G431xx']
HALDEF = ['-DUSE_HAL_DRIVER'] + [f'-DHAL_{m}_MODULE_ENABLED' for m in MODULES]
PREFIX = 'arm-none-eabi-'


class BuildError(RuntimeError):
    pass


def sh(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, errors='replace')
    out = (r.stdout + r.stderr)
    if check and r.returncode: raise BuildError(out.strip())
    return out


class Firmware:
    """Результат збирання: ELF, символи, дизасемблер, карта пам'яті."""
    def __init__(self, elf, d, log):
        self.elf, self.dir, self.log = elf, d, log
        with open(elf, 'rb') as fh:
            e = ELFFile(fh)
            self.segments = [(s['p_paddr'], s.data()) for s in e.iter_segments() if s['p_type'] == 'PT_LOAD' and s['p_filesz']]
            self.sections = [(s.name, s['sh_addr'], s['sh_size'], s['sh_type']) for s in e.iter_sections() if s['sh_flags'] & 2 and s['sh_size']]
            tab = e.get_section_by_name('.symtab')
            self.symbols, self.kind = {}, {}
            for s in tab.iter_symbols():
                if s.name and not s.name.startswith('$') and s['st_info']['type'] in ('STT_FUNC', 'STT_OBJECT', 'STT_NOTYPE'):
                    self.symbols[s.name] = (s['st_value'], s['st_size']); self.kind[s.name] = s['st_info']['type'][4:]

    def _user(self, top):
        """Чи належить одиниця трансляції студентові (зібрана в теці проєкту, а не з HAL або newlib)."""
        a = top.attributes; n = a['DW_AT_name'].value
        return not n.startswith(b'/') and a['DW_AT_comp_dir'].value.decode() == os.path.realpath(self.dir) if 'DW_AT_comp_dir' in a else False

    def user_code(self):
        """[(адреса, довжина)] функцій, скомпільованих з файлів користувача (без HAL і бібліотек)."""
        out = []
        with open(self.elf, 'rb') as fh:
            for cu in ELFFile(fh).get_dwarf_info().iter_CUs():
                top = cu.get_top_DIE()
                if not self._user(top): continue
                for d in top.iter_children():
                    if d.tag == 'DW_TAG_subprogram' and 'DW_AT_low_pc' in d.attributes and d.attributes['DW_AT_low_pc'].value: out.append((d.attributes['DW_AT_low_pc'].value & ~1, d.attributes['DW_AT_high_pc'].value))
        return out

    def vtype(self, name):
        """(код struct, чи масив) для глобальної змінної за даними DWARF; (None, False), якщо тип складений."""
        if not hasattr(self, '_vt'):
            self._vt = {}
            with open(self.elf, 'rb') as fh:
                for cu in ELFFile(fh).get_dwarf_info().iter_CUs():
                    top = cu.get_top_DIE()
                    if not self._user(top): continue
                    for d in top.iter_children():
                        if d.tag != 'DW_TAG_variable' or 'DW_AT_type' not in d.attributes or 'DW_AT_name' not in d.attributes: continue
                        t, arr = d.get_DIE_from_attribute('DW_AT_type'), False
                        while t.tag in ('DW_TAG_typedef', 'DW_TAG_volatile_type', 'DW_TAG_const_type', 'DW_TAG_array_type') and 'DW_AT_type' in t.attributes:
                            arr |= t.tag == 'DW_TAG_array_type'; t = t.get_DIE_from_attribute('DW_AT_type')
                        z = t.attributes['DW_AT_byte_size'].value if 'DW_AT_byte_size' in t.attributes else 0
                        e = t.attributes['DW_AT_encoding'].value if 'DW_AT_encoding' in t.attributes else None
                        c = None
                        if t.tag == 'DW_TAG_base_type' and z in (1, 2, 4, 8): c = {4: 'f', 8: 'd'}[z] if e == 4 else 'bhiq'[(1, 2, 4, 8).index(z)] if e in (5, 6) else 'BHIQ'[(1, 2, 4, 8).index(z)]
                        elif t.tag in ('DW_TAG_pointer_type', 'DW_TAG_enumeration_type') and z in (1, 2, 4): c = 'BHI'[(1, 2, 4).index(z)]
                        self._vt[d.attributes['DW_AT_name'].value.decode()] = (c, arr)
        return self._vt.get(name, (None, False))

    def where(self, pc):
        d = self.symbols.get('Default_Handler')
        if d and d[0] & ~1 == pc & ~3: return 'Default_Handler (обробник не визначено)'
        for n, (a, size) in self.symbols.items():
            if self.kind[n] == 'FUNC' and a & ~1 <= pc < (a & ~1) + max(size, 2): return f'{n}+0x{pc - (a & ~1):X}'
        return '?'

    def size(self):
        """Обсяг пам'яті, байти: text, data, bss, а також flash = text + data і ram = data + bss (без купи та стека)."""
        t, d, b = map(int, sh([PREFIX + 'size', self.elf]).splitlines()[1].split()[:3])
        s = dict((n, z) for n, _, z, _ in self.sections); hs = s.get('._user_heap_stack', 0)
        b -= hs if b >= hs else 0
        return dict(text=t, data=d, bss=b, flash=t + d, ram=d + b)

    def disasm(self, func=None, source=False, raw=False):
        """Дизасемблер функції (або всієї прошивки)."""
        o = sh([PREFIX + 'objdump', '-dS' if source else '-d', *([] if raw else ['--no-show-raw-insn']), *([f'--disassemble={func}'] if func else []), self.elf])
        o = o[o.find('Disassembly of'):] if 'Disassembly of' in o else o
        lines = [l.expandtabs(8) for l in o.splitlines() if l.strip() and not l.startswith('Disassembly')]
        return '\n'.join(l.split('/')[-1] if l.startswith('/') else l for l in lines)

    def map(self): return open(os.path.join(self.dir, 'fw.map')).read()
    def bin(self): p = os.path.join(self.dir, 'fw.bin'); sh([PREFIX + 'objcopy', '-O', 'binary', self.elf, p]); return open(p, 'rb').read()
    def hex(self): p = os.path.join(self.dir, 'fw.hex'); sh([PREFIX + 'objcopy', '-O', 'ihex', self.elf, p]); return open(p).read()


CACHE = os.path.join(tempfile.gettempdir(), f'stm32course_{os.getuid() if hasattr(os, "getuid") else 0}')


def _obj(src, flags):
    """Об'єктний файл бібліотеки ST із кешу (HAL компілюється один раз)."""
    k = hashlib.sha1((src + ' '.join(flags) + str(os.path.getmtime(src)) + _version()).encode()).hexdigest()[:16]
    o = os.path.join(CACHE, f'{os.path.basename(src)}.{k}.o')
    if not os.path.exists(o):
        os.makedirs(CACHE, exist_ok=True); tmp = f'{o}.{os.getpid()}'
        sh([PREFIX + 'gcc', *flags, '-w', '-c', src, '-o', tmp]); os.replace(tmp, o)
    return o


_ver = None
def _version():
    global _ver
    if _ver is None:
        if not shutil.which(PREFIX + 'gcc'): raise BuildError('не знайдено arm-none-eabi-gcc: встановіть пакети gcc-arm-none-eabi і libnewlib-arm-none-eabi')
        _ver = sh([PREFIX + 'gcc', '-dumpversion']).strip()
    return _ver


def build(src, hal=False, opt='-Os', warn='-Wall -Wextra', defs=(), extra='', ld=None, link='', keep=None):
    """Зібрати прошивку.

    src  — текст main.c або словник {'main.c': …, 'app.h': …};
    hal  — False: лише CMSIS (регістри), True: HAL + clock.c (170 МГц) + printf через USART2 з firmware/course;
    opt  — рівень оптимізації; extra — додаткові прапорці компілятора; ld — власний скрипт компонувальника (текст).
    """
    _version()
    d = keep or tempfile.mkdtemp(prefix='fw_')
    files = {'main.c': src} if isinstance(src, str) else dict(src)
    for n, t in files.items():
        with open(os.path.join(d, n), 'w', encoding='utf-8') as fh: fh.write(t.lstrip('\n'))
    base = [*CPU, opt, '-std=gnu11', '-ffunction-sections', '-fdata-sections', *DEF, *(HALDEF if hal else [])]
    flags = [*base, '-g3', *warn.split(), *(f'-D{x}' for x in defs), *extra.split(), '-I.', *([f'-I{FW}/course'] if hal else []), *INC]
    objs, log = [], []
    for n in files:
        if n.endswith(('.c', '.s', '.S')):
            log.append(sh([PREFIX + 'gcc', *flags, '-c', n, '-o', n + '.o'], cwd=d)); objs.append(n + '.o')
    lib = [f'{FW}/startup_stm32g431xx.s', f'{FW}/Core/Src/system_stm32g4xx.c', f'{FW}/course/syscalls.c']
    if hal:
        # clock.c має стояти перед startup: з двох слабких SysTick_Handler компонувальник бере перший
        lib = [f'{FW}/course/clock.c', f'{FW}/course/console.c'] + lib + [f'{HALD}/Src/{f}' for f in sorted(os.listdir(f'{HALD}/Src')) if f.endswith('.c')]
    lf = [*CPU, '-Os', '-g', '-std=gnu11', '-ffunction-sections', '-fdata-sections', *DEF, *(HALDEF if hal else []), *([f'-I{FW}/course'] if hal else []), *INC]
    with cf.ThreadPoolExecutor(os.cpu_count() or 2) as ex: objs += list(ex.map(lambda s: _obj(s, lf), lib))
    script = f'{FW}/STM32G431XX_FLASH.ld'
    if ld:
        script = os.path.join(d, 'custom.ld')
        with open(script, 'w', encoding='utf-8') as fh: fh.write(ld)
    log.append(sh([PREFIX + 'gcc', *CPU, *objs, f'-T{script}', '--specs=nano.specs', '-Wl,--gc-sections', '-Wl,-Map=fw.map', *link.split(), '-lm', '-o', 'fw.elf'], cwd=d))
    return Firmware(os.path.join(d, 'fw.elf'), d, '\n'.join(x for x in log if x.strip()).strip())


def cc(src, stage='asm', opt='-Os', extra='', hal=False):
    """Окремі етапи компіляції: stage = 'pp' (після препроцесора), 'asm' (асемблер), 'obj' (таблиця символів об'єктного файлу), 'reloc'."""
    _version(); d = tempfile.mkdtemp(prefix='cc_')
    open(os.path.join(d, 'a.c'), 'w', encoding='utf-8').write(src.lstrip('\n'))
    f = [PREFIX + 'gcc', *CPU, opt, '-std=gnu11', *DEF, *(HALDEF if hal else []), *extra.split(), *INC]
    if stage == 'pp': return sh([*f, '-E', '-P', 'a.c'], cwd=d)
    if stage == 'asm':
        out = sh([*f, '-S', '-fno-asynchronous-unwind-tables', 'a.c', '-o', '-'], cwd=d)
        skip = re.compile(r'^\s*\.(cpu|arch|fpu|eabi_attribute|file|syntax|thumb|ident|size|align|p2align|arch_extension)\b|^\s*@')
        return '\n'.join(l.expandtabs(8) for l in out.splitlines() if l.strip() and not skip.match(l))
    sh([*f, '-c', 'a.c', '-o', 'a.o'], cwd=d)
    return sh([PREFIX + ('nm' if stage == 'obj' else 'objdump'), *(['-S'] if stage == 'obj' else ['-dr', '--no-show-raw-insn']), 'a.o'], cwd=d)


def host_test(files, run=True, extra=''):
    """Зібрати й виконати код на комп'ютері (gcc): модульні тести логіки без МК."""
    d = tempfile.mkdtemp(prefix='host_')
    for n, t in files.items(): open(os.path.join(d, n), 'w', encoding='utf-8').write(t.lstrip('\n'))
    out = sh(['gcc', '-std=gnu11', '-Wall', '-Wextra', '-g', *extra.split(), *[n for n in files if n.endswith('.c')], '-lm', '-o', 'test'], cwd=d)
    if not run: return out
    r = subprocess.run(['./test'], cwd=d, capture_output=True, text=True, timeout=20, errors='replace')
    return (out + r.stdout + r.stderr + (f'\n[код завершення {r.returncode}]' if r.returncode else '')).strip()

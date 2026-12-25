"""Builds stm32/chip.json (pins, peripherals, registers, interrupts, DMA requests of the STM32G431RB).

Sources: the CMSIS device header and HAL headers in firmware/, the startup file, and the STM32CubeMX database.
Usage: python tools/extract_chip.py [~/STM32CubeMX]    (needed only to rebuild the table)
"""
import json, os, re, sys
import xml.etree.ElementTree as ET
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CUBE = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else '~/STM32CubeMX')
FW = f'{ROOT}/firmware'
h = open(f'{FW}/Drivers/CMSIS/Device/ST/STM32G4xx/Include/stm32g431xx.h', encoding='utf-8').read()
hal = open(f'{FW}/Drivers/STM32G4xx_HAL_Driver/Inc/stm32g4xx_hal_dma.h', encoding='utf-8').read()

# --- interrupts: name -> number, and the vector table order
irq = {n: int(v) for n, v in re.findall(r'^\s*(\w+)_IRQn\s*=\s*(-?\d+)', h, re.M)}

# --- register structures
structs = {}
for body, name in re.findall(r'typedef struct\s*\{([^}]*)\}\s*(\w+)_TypeDef;', h):
    off, regs = 0, {}
    for t, n, arr in re.findall(r'^\s*(?:__IO |__I |__O )?\s*(uint32_t|uint16_t|uint8_t)\s+(\w+)(?:\[(\d+)\w*\])?;', body, re.M):
        size = {'uint32_t': 4, 'uint16_t': 2, 'uint8_t': 1}[t]
        off = (off + size - 1) // size * size
        for i in range(int(arr or 1)):
            if not n.startswith('RESERVED'):
                regs[f'{n}{i}' if arr else n] = off
            off += size
    structs[name] = regs

# --- base addresses
env = {}
for n, e in re.findall(r'^#define\s+(\w+_BASE)\s+\(?([^/\n]*?)\)?\s*(?:/\*.*)?$', h, re.M):
    e = re.sub(r'(0x[0-9A-Fa-f]+|\d+)UL', r'\1', e)
    try: env[n] = eval(e, {}, env)
    except Exception: pass
periph = {}
for n, t, b in re.findall(r'^#define\s+(\w+)\s+\(\((\w+)_TypeDef \*\)\s*(\w+_BASE)\)', h, re.M):
    if b in env and t in structs: periph[n] = {'base': env[b], 'type': t}

# --- clock enable bits: peripheral -> (RCC register, bit)
clk = {}
for reg, n, b in re.findall(r'^#define\s+RCC_((?:AHB|APB)\w*?ENR\d?)_(\w+?)EN_Pos\s+\((\d+)U\)', h, re.M):
    clk[n] = [reg, int(b)]

# --- register fields: only names, positions and masks (used to print a register in readable form)
fields = {}
pos = dict(re.findall(r'^#define\s+(\w+)_Pos\s+\((\d+)U\)', h, re.M))
for n, m, p in re.findall(r'^#define\s+(\w+)_Msk\s+\((0x[0-9A-Fa-f]+)UL << (\w+)_Pos\)', h, re.M):
    if p in pos and n == p: fields[n] = [int(pos[p]), bin(int(m, 16)).count('1')]

# --- pins and alternate functions
ns = {'c': 'http://dummy'}
def strip(root):
    for e in root.iter(): e.tag = e.tag.split('}')[-1]
    return root
mcu = strip(ET.parse(f'{CUBE}/db/mcu/STM32G431R(6-8-B)Tx.xml').getroot())
pins = {}
for p in mcu.findall('Pin'):
    m = re.match(r'P([A-G])(\d+)', p.get('Name'))
    if m: pins[f'P{m[1]}{m[2]}'] = {'pos': p.get('Position'), 'sig': [s.get('Name') for s in p.findall('Signal') if s.get('Name') != 'GPIO'], 'af': {}}
modes = strip(ET.parse(f'{CUBE}/db/mcu/IP/GPIO-STM32G43x_gpio_v1_0_Modes.xml').getroot())
for p in modes.iter('GPIO_Pin'):
    m = re.match(r'P([A-G])(\d+)', p.get('Name'))
    if not m or f'P{m[1]}{m[2]}' not in pins: continue
    for s in p.findall('PinSignal'):
        for v in s.iter('PossibleValue'):
            a = re.match(r'GPIO_AF(\d+)_', v.text)
            if a and s.get('Name') != 'EVENTOUT': pins[f'P{m[1]}{m[2]}']['af'].setdefault(a[1], []).append(s.get('Name'))
dma = {n: int(v) for n, v in re.findall(r'#define DMA_REQUEST_(\w+)\s+(\d+)U', hal)}
json.dump(dict(irq=irq, structs=structs, periph=periph, clk=clk, fields=fields, pins=pins, dma=dma),
          open(f'{ROOT}/stm32/chip.json', 'w'), indent=None, separators=(',', ':'))
print(len(irq), 'irq,', len(periph), 'peripherals,', len(clk), 'clock bits,', len(fields), 'fields,', len(pins), 'pins,', len(dma), 'dma requests')

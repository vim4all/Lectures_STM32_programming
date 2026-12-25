"""Перевірка емулятора: справжня прошивка (GCC) проти значень, обчислених за формулами довідника RM0440.

Запуск: python tests/test_sim.py [назва …]
"""
import concurrent.futures as cf, math, os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from stm32.build import build, cc, host_test
from stm32.sim import Board, VDD

H = '#include "course.h"\n#include <stdio.h>\n'
INIT = 'HAL_Init(); clock_170mhz(); console_init(115200);'
R = '#include "stm32g4xx.h"\n'


def near(a, b, rel=0.01, ab=0): assert abs(a - b) <= max(rel * abs(b), ab), f'{a} != {b}'


def hal_blink():
    b = Board(build(H + 'int main(void){' + INIT + '''GPIO_InitTypeDef g={0}; __HAL_RCC_GPIOA_CLK_ENABLE(); g.Pin=GPIO_PIN_5; g.Mode=GPIO_MODE_OUTPUT_PP; HAL_GPIO_Init(GPIOA,&g);
      float x=1.5f; for(int i=0;i<5;i++){ x*=2; HAL_GPIO_TogglePin(GPIOA,GPIO_PIN_5); printf("%d %lu %d\\r\\n",i,HAL_RCC_GetHCLKFreq(),(int)x); HAL_Delay(9);} while(1) __WFI(); }''', hal=True)).run(ms=80)
    assert b.uart_text().splitlines()[4] == '4 170000000 48', b.uart_text()
    e = b.trace('PA5'); near(e[3][0] - e[2][0], 0.0115, .1); assert b.clk['hclk'] == 170e6; clean(b)


def clean(b): assert not b.warnings and not b.fault and not b.log, (b.warnings, b.fault, b.log)


def template():
    """Незмінений main.c шаблону STM32_C_Template."""
    from stm32.build import FW
    c = f'{FW}/Core/Src/'; f = {n: open(c + n).read() for n in ('main.c', 'stm32g4xx_it.c', 'stm32g4xx_hal_msp.c', 'stmGPIO.c')}
    f['main.c'] = f['main.c'].replace(', 500)', ', 5)')
    b = Board(build(f, hal=True)).run(ms=60)
    assert 'LED blink' in b.uart_text() and len(b.edges('PA5')) >= 2 and len(b.edges('PB0')) >= 2, b.uart_text(); clean(b)


def tim_pwm():
    b = Board(build(H + 'TIM_HandleTypeDef h; int main(void){' + INIT + '''__HAL_RCC_TIM2_CLK_ENABLE(); GPIO_InitTypeDef g={0}; g.Pin=GPIO_PIN_5; g.Mode=GPIO_MODE_AF_PP; g.Alternate=GPIO_AF1_TIM2; HAL_GPIO_Init(GPIOA,&g);
      h.Instance=TIM2; h.Init.Prescaler=16; h.Init.Period=999; h.Init.CounterMode=TIM_COUNTERMODE_UP; h.Init.AutoReloadPreload=TIM_AUTORELOAD_PRELOAD_ENABLE; HAL_TIM_PWM_Init(&h);
      TIM_OC_InitTypeDef o={0}; o.OCMode=TIM_OCMODE_PWM1; o.Pulse=250; HAL_TIM_PWM_ConfigChannel(&h,&o,TIM_CHANNEL_1); HAL_TIM_PWM_Start(&h,TIM_CHANNEL_1);
      HAL_Delay(3); __HAL_TIM_SET_COMPARE(&h,TIM_CHANNEL_1,700); while(1) __WFI(); }''', hal=True)).run(ms=9)
    near(b.freq('PA5'), 10e3, 1e-3); near(b.duty('PA5', 6e-3), .7, 2e-3); e = b.edges('PA5'); f = b.edges('PA5', False); near(f[5] - max(x for x in e if x < f[5]), 25e-6, 2e-3); clean(b)


def tim_irq_down_center():
    src = R + '''volatile uint32_t n, m; void TIM6_DAC_IRQHandler(void){ TIM6->SR=0; n++; } void TIM7_IRQHandler(void){ TIM7->SR=0; m++; }
    int main(void){ RCC->AHB2ENR|=1; RCC->APB1ENR1|=RCC_APB1ENR1_TIM6EN|RCC_APB1ENR1_TIM7EN|RCC_APB1ENR1_TIM3EN; (void)RCC->APB1ENR1;
      TIM6->PSC=15; TIM6->ARR=999; TIM6->DIER=1; TIM6->CR1=1; NVIC_EnableIRQ(TIM6_DAC_IRQn); TIM7->PSC=15; TIM7->ARR=249; TIM7->DIER=1; TIM7->EGR=1; TIM7->SR=0; TIM7->CR1=1; NVIC_EnableIRQ(TIM7_IRQn);
      GPIOA->MODER=(GPIOA->MODER&~(3<<12))|(2<<12); GPIOA->AFR[0]|=2<<24; TIM3->ARR=400; TIM3->CCR1=100; TIM3->CCMR1=6<<4; TIM3->CCER=1; TIM3->CR1=1<<5; TIM3->CR1|=1; while(1) __WFI(); }'''
    b = Board(build(src)).run(ms=20)
    near(b.var('n'), 20, ab=1); near(b.var('m'), 80, ab=1); near(b.freq('PA6'), 16e6 / 800, 2e-3); near(b.duty('PA6'), .25, .02); clean(b)


def tim_capture():
    """Перемичка PA5 (TIM2_CH1) → PA6 (TIM3_CH1): PWM input з режимом скидання."""
    src = R + '''volatile uint32_t per, wid; void TIM3_IRQHandler(void){ if(TIM3->SR & TIM_SR_CC1IF){ per=TIM3->CCR1; wid=TIM3->CCR2; } TIM3->SR=0; }
    int main(void){ RCC->AHB2ENR|=1; RCC->APB1ENR1|=3; (void)RCC->APB1ENR1; GPIOA->MODER=(GPIOA->MODER&~(0xF<<10))|(0xA<<10); GPIOA->AFR[0]|=(1<<20)|(2<<24);
      TIM2->ARR=3999; TIM2->CCR1=1000; TIM2->CCMR1=6<<4; TIM2->CCER=1; TIM2->CR1=1;
      TIM3->CCMR1=(1<<0)|(2<<8); TIM3->CCER=1|(1<<4)|(1<<5); TIM3->SMCR=(5<<4)|4; TIM3->DIER=2; TIM3->CR1=1; NVIC_EnableIRQ(TIM3_IRQn); while(1) __WFI(); }'''
    b = Board(build(src)); b.wire('PA6', 'PA5'); b.run(ms=5); near(b.var('per'), 4000, ab=2); near(b.var('wid'), 1000, ab=2); clean(b)


def encoder():
    b = Board(build(R + 'int main(void){ RCC->AHB2ENR|=1; RCC->APB1ENR1|=2; (void)RCC->APB1ENR1; GPIOA->MODER=(GPIOA->MODER&~(0xF<<12))|(0xA<<12); GPIOA->AFR[0]|=(2<<24)|(2<<28); TIM3->ARR=0xFFFF; TIM3->CCMR1=0x101; TIM3->SMCR=3; TIM3->CR1=1; while(1) __WFI(); }'))
    b.run(ms=1)
    def rot(n, t0):
        for k in range(n): 
            for i, (p, v) in enumerate((('PA6', 1), ('PA7', 1), ('PA6', 0), ('PA7', 0))): b.drive(p, v, t0 + (4 * k + i) * 1e-4)
    rot(5, 1e-3); b.run(ms=4); c1 = b.reg('TIM3.CNT'); assert c1 == 20, c1
    for k in range(3):
        for i, (p, v) in enumerate((('PA7', 1), ('PA6', 1), ('PA7', 0), ('PA6', 0))): b.drive(p, v, 6e-3 + (4 * k + i) * 1e-4)
    b.run(ms=4); assert b.reg('TIM3.CNT') == 8, b.reg('TIM3.CNT')


def tim1_deadtime():
    src = R + '''int main(void){ RCC->AHB2ENR|=1; RCC->APB2ENR|=RCC_APB2ENR_TIM1EN; (void)RCC->APB2ENR; GPIOA->MODER=(GPIOA->MODER&~((3<<14)|(3<<16)))|(2<<14)|(2<<16); GPIOA->AFR[0]|=6u<<28; GPIOA->AFR[1]|=6;
      TIM1->ARR=799; TIM1->CCR1=400; TIM1->CCMR1=6<<4; TIM1->CCER=5; TIM1->BDTR=TIM_BDTR_MOE|16; TIM1->CR1=1; while(1) __WFI(); }'''
    b = Board(build(src)).run(ms=1); clean(b)
    r, f = b.edges('PA8', t0=2e-4), b.edges('PA7', False, t0=2e-4); near(b.freq('PA8', 1e-4), 20e3, 1e-3); near(r[1] - max(x for x in f if x <= r[1]), 1e-6, .01)


def exti_nvic():
    """Вкладені переривання: EXTI (пріоритет 1) перериває SysTick (15)."""
    src = R + '''volatile uint32_t p, order[4], k; void SysTick_Handler(void){ if(k==0){ order[k++]=1; EXTI->SWIER1=1<<13; for(volatile int i=0;i<50;i++); order[k++]=3; } }
      void EXTI15_10_IRQHandler(void){ if(k<4) order[k++]=2; EXTI->PR1=1<<13; p++; }
      int main(void){ RCC->AHB2ENR|=4; RCC->APB2ENR|=1; (void)RCC->APB2ENR; GPIOC->MODER&=~(3u<<26); SYSCFG->EXTICR[3]=2<<4; EXTI->RTSR1=1<<13; EXTI->IMR1=1<<13; NVIC_SetPriority(EXTI15_10_IRQn,1); NVIC_EnableIRQ(EXTI15_10_IRQn); SysTick_Config(16000); while(1) __WFI(); }'''
    b = Board(build(src)); b.press(5e-3); b.press(100e-3, bounce=3); b.run(ms=200)
    assert b.var('order')[:3] == [1, 2, 3] and b.var('p') == 1 + 1 + (4 + 3), (b.var('order'), b.var('p')); clean(b)


def fault():
    b = Board(build(R + 'volatile uint32_t cfsr,bfar; void HardFault_Handler(void){ cfsr=SCB->CFSR; bfar=SCB->BFAR; while(1) __WFI(); } int main(void){ *(volatile uint32_t*)0x30000000=1; while(1); }')).run(ms=1)
    assert b.var('cfsr') == 0x8200 and b.var('bfar') == 0x30000000, b.log


def gating():
    b = Board(build(R + 'int main(void){ GPIOA->MODER=0; while(1) __WFI(); }')).run(ms=1); assert 'GPIOA' in b.warnings[0][1], b.warnings


def uart_echo_irq():
    src = H + '''uint8_t c; void USART2_IRQHandler(void){ HAL_UART_IRQHandler(&huart2); } void HAL_UART_RxCpltCallback(UART_HandleTypeDef*h){ uint8_t d=c^0x20; HAL_UART_Transmit(h,&d,1,10); HAL_UART_Receive_IT(h,&c,1); }
      int main(void){''' + INIT + 'HAL_NVIC_EnableIRQ(USART2_IRQn); HAL_UART_Receive_IT(&huart2,&c,1); while(1) __WFI(); }'
    b = Board(build(src, hal=True)); b.uart_send('Hello', t=2e-3, gap=2e-4); b.run(ms=5); assert b.uart_text() == 'hELLO', b.uart_text(); clean(b)
    t = [x for x in b.trace('PA2') if x[0] > 1e-3]; near(t[1][0] - t[0][0], 4 / 115200, .01)       # 'h' = 0x68: старт і три нулі


def uart_dma():
    src = H + '''DMA_HandleTypeDef dt, dr; uint8_t rx[64]; volatile uint16_t got; void DMA1_Channel1_IRQHandler(void){ HAL_DMA_IRQHandler(&dt);} void DMA1_Channel2_IRQHandler(void){ HAL_DMA_IRQHandler(&dr);} void USART2_IRQHandler(void){ HAL_UART_IRQHandler(&huart2);} 
      void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef*h, uint16_t n){ got=n; HAL_UART_Transmit_DMA(h, rx, n);} 
      static void d(DMA_HandleTypeDef*x, DMA_Channel_TypeDef*c, uint32_t r, uint32_t dir){ x->Instance=c; x->Init.Request=r; x->Init.Direction=dir; x->Init.MemInc=DMA_MINC_ENABLE; HAL_DMA_Init(x);} 
      int main(void){''' + INIT + '''__HAL_RCC_DMA1_CLK_ENABLE(); __HAL_RCC_DMAMUX1_CLK_ENABLE(); d(&dt,DMA1_Channel1,DMA_REQUEST_USART2_TX,DMA_MEMORY_TO_PERIPH); d(&dr,DMA1_Channel2,DMA_REQUEST_USART2_RX,DMA_PERIPH_TO_MEMORY); __HAL_LINKDMA(&huart2,hdmatx,dt); __HAL_LINKDMA(&huart2,hdmarx,dr);
      HAL_NVIC_EnableIRQ(DMA1_Channel1_IRQn); HAL_NVIC_EnableIRQ(DMA1_Channel2_IRQn); HAL_NVIC_EnableIRQ(USART2_IRQn); HAL_UARTEx_ReceiveToIdle_DMA(&huart2,rx,64); while(1) __WFI(); }'''
    b = Board(build(src, hal=True)); b.uart_send('set freq 1000', t=2e-3); b.run(ms=8); assert b.var('got') == 13 and b.uart_text() == 'set freq 1000', (b.var('got'), b.uart_text(), b.warnings); clean(b)


def uart_baud_mismatch():
    b = Board(build(H + 'int main(void){ HAL_Init(); clock_170mhz(); console_init(9600); printf("Hi"); while(1) __WFI(); }', hal=True)).run(ms=5); assert b.uart_text() != 'Hi'
    b = Board(b.fw).uart_host(9600).run(ms=5); assert b.uart_text() == 'Hi'


def adc_poll():
    src = H + 'ADC_HandleTypeDef a; volatile uint32_t v; int main(void){' + INIT + '''__HAL_RCC_ADC12_CLK_ENABLE(); GPIO_InitTypeDef g={0}; g.Pin=GPIO_PIN_0; g.Mode=GPIO_MODE_ANALOG; HAL_GPIO_Init(GPIOA,&g);
      a.Instance=ADC1; a.Init.ClockPrescaler=ADC_CLOCK_SYNC_PCLK_DIV4; a.Init.Resolution=ADC_RESOLUTION_12B; a.Init.DataAlign=ADC_DATAALIGN_RIGHT; a.Init.ScanConvMode=ADC_SCAN_DISABLE; a.Init.EOCSelection=ADC_EOC_SINGLE_CONV; a.Init.NbrOfConversion=1; a.Init.ExternalTrigConv=ADC_SOFTWARE_START; a.Init.Overrun=ADC_OVR_DATA_OVERWRITTEN;
      if(HAL_ADC_Init(&a)!=HAL_OK) Error_Handler(); HAL_ADCEx_Calibration_Start(&a, ADC_SINGLE_ENDED); ADC_ChannelConfTypeDef c={0}; c.Channel=ADC_CHANNEL_1; c.Rank=ADC_REGULAR_RANK_1; c.SamplingTime=ADC_SAMPLETIME_47CYCLES_5; c.SingleDiff=ADC_SINGLE_ENDED; c.OffsetNumber=ADC_OFFSET_NONE; if(HAL_ADC_ConfigChannel(&a,&c)!=HAL_OK) Error_Handler();
      while(1){ HAL_ADC_Start(&a); HAL_ADC_PollForConversion(&a,10); v=HAL_ADC_GetValue(&a); HAL_Delay(1);} }'''
    b = Board(build(src, hal=True)); b.analog('PA0', 1.65); b.run(ms=10); near(b.var('v'), 2048, ab=1); clean(b)


def adc_tim_dma_dac():
    """TIM6 TRGO → ЦАП (DMA, синус) → перемичка всередині PA4 → АЦП2? (канал 17) — тут АЦП1 вимірює PA0 за тим самим TRGO."""
    src = R + '''uint16_t buf[64], sinus[32]; volatile uint32_t half, full; void DMA1_Channel1_IRQHandler(void){ if(DMA1->ISR & DMA_ISR_HTIF1) half++; if(DMA1->ISR & DMA_ISR_TCIF1) full++; DMA1->IFCR=0xF; }
    #include <math.h>
    int main(void){ for(int i=0;i<32;i++) sinus[i]=(uint16_t)(2048+1000*sinf(6.2831853f*i/32)); RCC->AHB1ENR|=5; RCC->AHB2ENR|=1|RCC_AHB2ENR_ADC12EN|RCC_AHB2ENR_DAC1EN; RCC->APB1ENR1|=RCC_APB1ENR1_TIM6EN; (void)RCC->APB1ENR1;
      ADC12_COMMON->CCR=1<<16; ADC1->CR=0; ADC1->CR=ADC_CR_ADVREGEN; for(volatile int i=0;i<200;i++); ADC1->CR|=ADC_CR_ADCAL; while(ADC1->CR&ADC_CR_ADCAL); ADC1->ISR=1; ADC1->CR|=1; while(!(ADC1->ISR&1));
      ADC1->SQR1=1<<6; ADC1->CFGR=ADC_CFGR_DMAEN|ADC_CFGR_DMACFG|(13<<5)|(1<<10); DMAMUX1_Channel0->CCR=5; DMA1_Channel1->CPAR=(uint32_t)&ADC1->DR; DMA1_Channel1->CMAR=(uint32_t)buf; DMA1_Channel1->CNDTR=64; DMA1_Channel1->CCR=(1<<10)|(1<<8)|(1<<7)|(1<<5)|6|1; NVIC_EnableIRQ(DMA1_Channel1_IRQn);
      DMAMUX1_Channel1->CCR=6; DMA1_Channel2->CPAR=(uint32_t)&DAC1->DHR12R1; DMA1_Channel2->CMAR=(uint32_t)sinus; DMA1_Channel2->CNDTR=32; DMA1_Channel2->CCR=(1<<10)|(1<<8)|(1<<7)|(1<<5)|(1<<4)|1; DAC1->CR=1|2|(7<<2)|(1<<12);
      ADC1->CR|=ADC_CR_ADSTART; TIM6->ARR=999; TIM6->CR2=2<<4; TIM6->CR1=1; while(1) __WFI(); }'''
    b = Board(build(src)); b.analog('PA0', lambda t: 1.65 + math.sin(2 * math.pi * 500 * t)); b.run(ms=20); clean(b)
    ts = [s[0] for s in b.samples]; near(ts[20] - ts[19], 1 / 16e3, 1e-6); near(b.var('full'), 5, ab=1); near(b.var('half'), b.var('full'), ab=1)
    for t, *_, u, code in b.samples[-5:]: near(code, int((1.65 + math.sin(2 * math.pi * 500 * t)) / VDD * 4096), ab=1)
    d = b.aout['PA4']; near(max(u for _, u in d), (3048) / 4096 * 3.3, .01); near(d[40][0] - d[8][0], 32 / 16e3, .01)


def i2c_mem():
    class Reg:
        def __init__(s): s.m = {0x75: 0x68, 0x3B: 0x12, 0x3C: 0x34}; s.p = None
        def start(s, r): s.first = not r
        def write(s, b):
            if s.first: s.p = b; s.first = False
            else: s.m[s.p] = b; s.p += 1
        def read(s): v = s.m.get(s.p, 0); s.p += 1; return v
    src = H + 'I2C_HandleTypeDef h; volatile uint8_t id, d[2]; volatile int e1, e2; int main(void){' + INIT + '''__HAL_RCC_GPIOB_CLK_ENABLE(); __HAL_RCC_I2C1_CLK_ENABLE(); GPIO_InitTypeDef g={0}; g.Pin=GPIO_PIN_8|GPIO_PIN_9; g.Mode=GPIO_MODE_AF_OD; g.Alternate=GPIO_AF4_I2C1; HAL_GPIO_Init(GPIOB,&g);
      h.Instance=I2C1; h.Init.Timing=0x30A0A7FB; h.Init.AddressingMode=I2C_ADDRESSINGMODE_7BIT; HAL_I2C_Init(&h); HAL_I2C_Mem_Read(&h,0x68<<1,0x75,1,(uint8_t*)&id,1,100); uint8_t z=0x5A; e1=HAL_I2C_Mem_Write(&h,0x68<<1,0x6B,1,&z,1,100); HAL_I2C_Mem_Read(&h,0x68<<1,0x3B,1,(uint8_t*)d,2,100); e2=HAL_I2C_IsDeviceReady(&h,0x50<<1,1,10); while(1) __WFI(); }'''
    dev = Reg(); b = Board(build(src, hal=True)).i2c_attach(dev, 0x68); b.run(ms=30)
    assert b.var('id') == 0x68 and b.var('d') == [0x12, 0x34] and dev.m[0x6B] == 0x5A and b.var('e1') == 0 and b.var('e2') == 1, (b.var('id'), b.var('d'), dev.m, b.var('e1'), b.var('e2'), b.i2c_log, b.warnings); clean(b)


def spi_xfer():
    class Dev:
        got = []
        def xfer(s, b): s.got.append(b); return (b + 1) & 0xFF
    src = H + 'SPI_HandleTypeDef h; uint8_t r[4]; int main(void){' + INIT + '''__HAL_RCC_SPI1_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE(); GPIO_InitTypeDef g={0}; g.Pin=GPIO_PIN_5|GPIO_PIN_6|GPIO_PIN_7; g.Mode=GPIO_MODE_AF_PP; g.Alternate=GPIO_AF5_SPI1; HAL_GPIO_Init(GPIOA,&g); g.Pin=GPIO_PIN_6; g.Mode=GPIO_MODE_OUTPUT_PP; HAL_GPIO_WritePin(GPIOB,GPIO_PIN_6,1); HAL_GPIO_Init(GPIOB,&g);
      h.Instance=SPI1; h.Init.Mode=SPI_MODE_MASTER; h.Init.Direction=SPI_DIRECTION_2LINES; h.Init.DataSize=SPI_DATASIZE_8BIT; h.Init.NSS=SPI_NSS_SOFT; h.Init.BaudRatePrescaler=SPI_BAUDRATEPRESCALER_32; h.Init.FirstBit=SPI_FIRSTBIT_MSB; HAL_SPI_Init(&h); uint8_t t[4]={1,2,3,0x80};
      HAL_GPIO_WritePin(GPIOB,GPIO_PIN_6,0); HAL_SPI_TransmitReceive(&h,t,r,4,100); HAL_GPIO_WritePin(GPIOB,GPIO_PIN_6,1); while(1) __WFI(); }'''
    d = Dev(); b = Board(build(src, hal=True)).spi_attach(d, cs='PB6').run(ms=5); assert d.got == [1, 2, 3, 128] and b.var('r') == [2, 3, 4, 129], (d.got, b.var('r')); clean(b); near(b.spi_log[0][4], 170e6 / 32)


def cordic_dwt():
    src = R + '''volatile int32_t s; volatile uint32_t c1; int main(void){ RCC->AHB1ENR|=8; (void)RCC->AHB1ENR; CoreDebug->DEMCR|=1<<24; DWT->CTRL|=1; CORDIC->CSR=1|(6<<4); uint32_t t=DWT->CYCCNT; CORDIC->WDATA=(int32_t)(0.25f*2147483648.0f/1.5f); s=CORDIC->RDATA; c1=DWT->CYCCNT-t; while(1) __WFI(); }'''
    b = Board(build(src)).run(ms=1); near(b.var('s', 'i') / 2 ** 31, math.sin(math.pi / 6), 1e-4); assert 2 < b.var('c1') < 60, b.var('c1'); clean(b)


def rtos_pendsv():
    """Перемикання двох задач з PSP у PendSV."""
    src = R + '''uint32_t s1[128], s2[128]; uint32_t *sp[2]; volatile uint32_t cur, a, bb; volatile float fa=1, fb=1;
    void t1(void){ while(1){ a++; fa=fa*1.0001f; } } void t2(void){ while(1){ bb++; fb=fb*1.0002f; } }
    static uint32_t* mk(uint32_t*top, void(*f)(void)){ *--top=1u<<24; *--top=(uint32_t)f; *--top=0; for(int i=0;i<5;i++)*--top=0; *--top=0xFFFFFFFD; for(int i=0;i<8;i++)*--top=0; return top; }
    void SysTick_Handler(void){ SCB->ICSR=SCB_ICSR_PENDSVSET_Msk; }
    __attribute__((used)) uint32_t* next(uint32_t*p){ sp[cur]=p; cur^=1; return sp[cur]; }
    __attribute__((naked)) void PendSV_Handler(void){ __asm volatile("mrs r0,psp\\n tst lr,#0x10\\n it eq\\n vstmdbeq r0!,{s16-s31}\\n stmdb r0!,{r4-r11,lr}\\n bl next\\n ldmia r0!,{r4-r11,lr}\\n tst lr,#0x10\\n it eq\\n vldmiaeq r0!,{s16-s31}\\n msr psp,r0\\n bx lr"); }
    __attribute__((naked)) void SVC_Handler(void){ __asm volatile("ldr r1,=sp\\n ldr r0,[r1]\\n ldmia r0!,{r4-r11,lr}\\n msr psp,r0\\n bx lr"); }
    int main(void){ sp[0]=mk(s1+128,t1); sp[1]=mk(s2+128,t2); NVIC_SetPriority(PendSV_IRQn,15); SysTick_Config(16000); __asm volatile("svc 0"); while(1); }'''
    b = Board(build(src)).run(ms=10); a, c = b.var('a'), b.var('bb'); assert a > 1000 and abs(a - c) < .3 * a, (a, c, b.log, b.fault)
    near(b.var('fa', 'f'), 1.0001 ** a, .02); near(b.var('fb', 'f'), 1.0002 ** c, .02); clean(b)


def bitbang():
    """Імпульси з прямолінійного коду мають ненульову тривалість."""
    b = Board(build(R + 'volatile uint32_t c1; int main(void){ RCC->AHB2ENR|=1; (void)RCC->AHB2ENR; GPIOA->MODER=(GPIOA->MODER&~(3<<10))|(1<<10); GPIOA->BSRR=1<<5; __NOP(); __NOP(); __NOP(); __NOP(); GPIOA->BRR=1<<5; while(1) __WFI(); }')).run(ms=1)
    e, f = b.edges('PA5'), b.edges('PA5', False); assert 4 <= round((f[0] - e[0]) * 16e6) <= 7, (e, f)


def systick_first():
    """Перше переривання — через повний період після SysTick_Config, а не одразу."""
    b = Board(build(R + 'volatile uint32_t n; void SysTick_Handler(void){ n++; } int main(void){ SysTick_Config(16000); while(1) __WFI(); }')).run(ms=10.5)
    near(b.exceptions[0][0], 1e-3, .02); assert b.var('n') == 10, b.var('n')


def superloop_skip():
    """Дві неблокувальні задачі в суперциклі на 170 МГц: 3 с моделюються швидко, а періоди правильні."""
    import time
    b = Board(build(H + 'int main(void){' + INIT + '__HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE(); GPIO_InitTypeDef g={0}; g.Pin=GPIO_PIN_5; g.Mode=GPIO_MODE_OUTPUT_PP; HAL_GPIO_Init(GPIOA,&g); g.Pin=GPIO_PIN_0; HAL_GPIO_Init(GPIOB,&g); uint32_t a=0,c=0; while(1){ if(HAL_GetTick()-a>=100){a+=100; HAL_GPIO_TogglePin(GPIOA,GPIO_PIN_5);} if(HAL_GetTick()-c>=35){c+=35; HAL_GPIO_TogglePin(GPIOB,GPIO_PIN_0);} } }', hal=True))
    t = time.time(); b.run(s=3); assert time.time() - t < 12, time.time() - t; near(b.freq('PA5'), 5, .005); near(b.freq('PB0'), 1 / .07, .005); clean(b)


def itm():
    b = Board(build(R + "int main(void){ ITM_SendChar('A'); ITM_SendChar('b'); while(1) __WFI(); }")).run(ms=1); assert b.itm_text() == 'Ab', b.itm


def adc_vrefint_ovs():
    """Напруга живлення за VREFINT (канал 18) і зменшення шуму апаратним накопиченням ×64."""
    import random
    src = R + '''volatile uint32_t mv, v[40], k; static uint32_t get(uint32_t ch){ ADC1->SQR1=ch<<6; ADC1->CR|=ADC_CR_ADSTART; while(!(ADC1->ISR&ADC_ISR_EOC)); return ADC1->DR; }
    int main(void){ RCC->AHB2ENR|=1|RCC_AHB2ENR_ADC12EN; (void)RCC->AHB2ENR; ADC12_COMMON->CCR=(1<<16)|ADC_CCR_VREFEN; ADC1->CR=0; ADC1->CR=ADC_CR_ADVREGEN; for(volatile int i=0;i<200;i++); ADC1->ISR=1; ADC1->CR|=1; while(!(ADC1->ISR&1));
      mv=3000*(*(const uint16_t*)0x1FFF75AA)/get(18); for(k=0;k<20;k++) v[k]=get(1); ADC1->CFGR2=1|(5<<2)|(6<<5); for(;k<40;k++) v[k]=get(1); while(1) __WFI(); }'''
    rnd = random.Random(1); b = Board(build(src), vdda=3.0); b.analog('PA0', lambda t: 1.5 + rnd.gauss(0, .01)); b.run(ms=20)
    near(b.var('mv'), 3000, .003); v = b.var('v'); sd = lambda x: (sum((q - sum(x) / len(x)) ** 2 for q in x) / len(x)) ** .5
    near(sum(v[20:]) / 20, 2048, .002); assert sd(v[20:]) < sd(v[:20]) / 4, (sd(v[:20]), sd(v[20:])); clean(b)


def hal_delay_exact():
    """HAL_Delay(N) триває N + 1 мс, якщо почалася одразу після відліку SysTick."""
    b = Board(build(H + 'volatile uint32_t t[6]; int main(void){ HAL_Init(); clock_170mhz(); for(int i=0;i<6;i++){ t[i]=HAL_GetTick(); HAL_Delay(9);} while(1) __WFI(); }', hal=True)).run(ms=80); assert b.var('t') == [0, 10, 20, 30, 40, 50], b.var('t'); clean(b)


def flash_write():
    b = Board(build(R + 'volatile uint32_t v, e; int main(void){ volatile uint32_t *p=(volatile uint32_t*)0x08010000; e=p[1]; *p=9; for(volatile int i=0;i<5;i++); v=*p; while(1) __WFI(); }')).run(ms=1); assert b.var('v') == b.var('e') == 0xFFFFFFFF and 'Flash' in b.warnings[0][1], (b.var('v'), b.warnings)


def timer_exact_when_busy():
    """Таймер не накопичує похибки, коли ядро зайняте довгими блоками команд."""
    b = Board(build(R + 'volatile uint32_t n; int main(void){ RCC->AHB2ENR|=1; RCC->APB1ENR1|=RCC_APB1ENR1_TIM2EN; (void)RCC->APB1ENR1; GPIOA->MODER=(GPIOA->MODER&~(3u<<10))|(2u<<10); GPIOA->AFR[0]|=1u<<20; TIM2->ARR=799; TIM2->CCR1=400; TIM2->CCMR1=0x60; TIM2->CCER=1; TIM2->EGR=1; TIM2->CR1=1; while(1){ n=n*3+1; n^=n>>3; n=n*5+7; n^=n>>5; n/=3; } }')).run(ms=20)
    e = b.edges('PA5')[1:]                # момент першого фронту залежить від оцінки тривалості команди, що запускає таймер
    d = [y - x for x, y in zip(e, e[1:])]
    assert len(d) > 380 and max(abs(x - 50e-6) for x in d) < 1e-9, (len(d), min(d), max(d)); clean(b)


def watchdog():
    b = Board(build(R + 'int main(void){ IWDG->KR=0xCCCC; IWDG->KR=0x5555; IWDG->PR=0; IWDG->RLR=79; IWDG->KR=0xAAAA; while(1) __WFI(); }')).run(ms=35)
    assert len(b.resets) == 4 and 'IWDG' in b.resets[1][1], b.resets; near(b.resets[2][0] - b.resets[1][0], .01, .02); assert b.reg('RCC.CSR') >> 29 & 1


def reset_flags():
    """Після програмного скидання встановлено SFTRSTF; запис WINR перезавантажує сторожовий таймер."""
    b = Board(build(R + 'volatile uint32_t csr; int main(void){ csr=RCC->CSR; if(!(csr&RCC_CSR_SFTRSTF)) NVIC_SystemReset(); IWDG->KR=0xCCCC; IWDG->KR=0x5555; IWDG->PR=0; IWDG->RLR=79; IWDG->WINR=0xFFF; while(1) __WFI(); }')).run(ms=9)
    assert len(b.resets) == 2 and b.var('csr') >> 28 & 1, (b.resets, hex(b.var('csr'))); b.run(ms=3); assert len(b.resets) >= 3 and 'IWDG' in b.resets[2][1], b.resets


def systick_countflag():
    """COUNTFLAG = 0 одразу після VAL = 0 на ввімкненому SysTick і 1 після повного періоду."""
    b = Board(build(R + 'volatile uint32_t a=7,c=7; int main(void){ SysTick->LOAD=15999; SysTick->VAL=0; SysTick->CTRL=5; for(volatile int i=0;i<100;i++); SysTick->VAL=0; SysTick->CTRL=5; a=SysTick->CTRL>>16&1; (void)SysTick->VAL; for(volatile int i=0;i<4000;i++); c=SysTick->CTRL>>16&1; while(1) __WFI(); }')).run(ms=20)
    assert (b.var('a'), b.var('c')) == (0, 1), (b.var('a'), b.var('c'))


def uart_brr_min():
    """BRR < 16 довідник забороняє: емулятор попереджає."""
    c = R + 'int main(void){ RCC->APB1ENR1|=RCC_APB1ENR1_USART2EN; (void)RCC->APB1ENR1; USART2->BRR=%d; USART2->CR1=9; USART2->TDR=65; while(1) __WFI(); }'
    w = lambda v: any('BRR' in x for _, x in Board(build(c % v)).run(ms=1).warnings); assert w(8) and not w(16)


def stages():
    assert 'bx' in cc('int f(int a){return a*3;}'); assert ' T f' in cc('int f(int a){return a*3;}', 'obj')
    assert 'ok' in host_test({'t.c': '#include <stdio.h>\nint main(void){puts("ok");return 0;}'})
    f = build(R + 'int x=5; int y; const int z=7; int main(void){ y=x+z; while(1); }'); s = f.size(); assert s['data'] >= 4 and s['flash'] < 3000 and 'main' in f.disasm('main') and f.bin()[:4] == b'\x00\x80\x00\x20', s


TESTS = {k: v for k, v in list(globals().items()) if callable(v) and k in ('hal_blink', 'template', 'tim_pwm', 'tim_irq_down_center', 'tim_capture', 'encoder', 'tim1_deadtime', 'exti_nvic', 'fault', 'gating', 'uart_echo_irq', 'uart_dma', 'uart_baud_mismatch', 'adc_poll', 'adc_tim_dma_dac', 'i2c_mem', 'spi_xfer', 'cordic_dwt', 'rtos_pendsv', 'bitbang', 'timer_exact_when_busy', 'hal_delay_exact', 'flash_write', 'adc_vrefint_ovs', 'itm', 'superloop_skip', 'systick_first', 'watchdog', 'reset_flags', 'uart_brr_min', 'systick_countflag', 'stages')}


def one(n):
    try: TESTS[n](); return n, None
    except Exception: return n, traceback.format_exc(limit=-2)


if __name__ == '__main__':
    names = [n for n in TESTS if not sys.argv[1:] or n in sys.argv[1:]]
    if len(names) > 1: build(H + 'int main(void){while(1);}', hal=True)      # заповнити кеш HAL один раз
    with cf.ProcessPoolExecutor(min(len(names), 4)) as ex: res = list(ex.map(one, names))
    for n, e in res: print('OK  ' if not e else 'FAIL', n, '' if not e else '\n' + e)
    sys.exit(any(e for _, e in res))

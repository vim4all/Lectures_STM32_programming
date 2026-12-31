<div align="center">

# 🔧 Проєктування програмно-апаратних засобів радіотехнічних систем

**Програмування STM32 мовою C: інтерактивний конспект лекцій і лабораторні роботи українською мовою**

Національний університет «Чернігівська політехніка»

[![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming)
[![PDF](https://img.shields.io/badge/PDF-завантажити-B31B1B?logo=adobeacrobatreader&logoColor=white)](https://github.com/vim4all/Lectures_STM32_programming/releases/latest)
[![Відеолекції](https://img.shields.io/badge/Відеолекції-15-FF0000?logo=youtube&logoColor=white)](https://vim4all.github.io/video/stm32/)
[![Check notebooks](https://github.com/vim4all/Lectures_STM32_programming/actions/workflows/notebooks.yml/badge.svg)](https://github.com/vim4all/Lectures_STM32_programming/actions/workflows/notebooks.yml)
![STM32G431](https://img.shields.io/badge/STM32-G431RB-03234B?logo=stmicroelectronics&logoColor=white)
![C](https://img.shields.io/badge/C-GCC_Arm-A8B9CC?logo=c&logoColor=white)
![Jupyter](https://img.shields.io/badge/Jupyter-notebooks-F37626?logo=jupyter&logoColor=white)
![Мова](https://img.shields.io/badge/мова-українська-FFD500?labelColor=0057B7)

</div>

---

> [!NOTE]
> **🇬🇧 In English: Hardware and Software Design for Radio Systems (STM32 programming in C).** 15 interactive lectures and 5 lab works in Jupyter notebooks, taught in Ukrainian at Chernihiv Polytechnic National University by Bohdan Pakhaliuk, PhD.
>
> **Topics:** Cortex-M4 architecture, C for microcontrollers, compilation, linking and startup, project setup and debugging, clocks and GPIO, interrupts, timers, UART, SPI, I²C, ADC, DAC, DMA, signal processing, firmware architecture, and AI-assisted firmware development.
>
> **Inside:** the C code in the notebooks is compiled by the real `arm-none-eabi-gcc` and runs in an emulator of the STM32G431, so you can see pin waveforms, registers and timing without a board. The same code builds for a NUCLEO-G431RB. Free to reuse under [CC BY 4.0](LICENSE) (the firmware folder has its own licences).
>
> **Video:** [15 video lectures](https://vim4all.github.io/video/stm32/) in Ukrainian, with chapters.

**Викладач:** Пахалюк Богдан Петрович, доктор філософії

**Дисципліна:** ВК14. Проєктування програмно-апаратних засобів радіотехнічних систем (15 лекцій, 5 лабораторних робіт)

**Мова викладання:** українська

## ✨ Що всередині

Кожна лекція — окремий Jupyter-зошит, який можна відкрити й виконати незалежно від інших.

- 🎬 **[Відеолекції](https://vim4all.github.io/video/stm32/)**: 15 відео з розділами, посилання є і в таблиці змісту нижче
- 📖 **Теорія** з поясненням, чому апаратура влаштована саме так, і розв'язаними прикладами
- ⚙️ **Справжні прошивки просто в зошиті**: код на C компілює GCC для Arm, а виконує емулятор STM32G431RB. Результат видно як осцилограму виводів, вміст регістрів, текст у терміналі чи кількість тактів
- 🔬 **Інтерактивні моделі**: змінюйте параметри повзунками й одразу бачте результат
- 🔌 **Схеми**, побудовані кодом у [SchemDraw](https://schemdraw.readthedocs.io/)
- 🧪 **Лабораторні роботи** з індивідуальними варіантами й **автоматичною перевіркою** програми студента
- 🎛️ **Той самий код для плати**: тека `firmware/` збирає й записує програми в NUCLEO-G431RB
- 🤖 **Штучний інтелект у розробленні**: як ставити завдання, перевіряти згенерований код і де моделі помиляються
- ✅ **Питання для самоперевірки** та 📝 **задачі** з розв'язаннями
- 📖 **[Глосарій](Глосарій.md)**: українсько-англійський словник термінів

> ⚠️ Емулятор навчальний: він наближено враховує тривалість команд і моделює лише периферію, потрібну для курсу. Остаточна перевірка — завжди на платі.

## 📥 Завантажити PDF

Готові PDF-версії публікуються як файли [релізу](../../releases/latest). Інтерактивні графіки в PDF показано для значень параметрів за замовчуванням.

- 📘 [Усі лекції одним файлом (PDF)](../../releases/latest/download/Lectures_all.pdf)
- 📖 [Глосарій (PDF)](../../releases/latest/download/Glossary.pdf)

| Лекції | | | Лабораторні роботи |
|:---:|:---:|:---:|:---:|
| [Лекція 1](../../releases/latest/download/Lecture_01.pdf) | [Лекція 2](../../releases/latest/download/Lecture_02.pdf) | [Лекція 3](../../releases/latest/download/Lecture_03.pdf) | [Лаб. 1](../../releases/latest/download/Lab_1.pdf) |
| [Лекція 4](../../releases/latest/download/Lecture_04.pdf) | [Лекція 5](../../releases/latest/download/Lecture_05.pdf) | [Лекція 6](../../releases/latest/download/Lecture_06.pdf) | [Лаб. 2](../../releases/latest/download/Lab_2.pdf) |
| [Лекція 7](../../releases/latest/download/Lecture_07.pdf) | [Лекція 8](../../releases/latest/download/Lecture_08.pdf) | [Лекція 9](../../releases/latest/download/Lecture_09.pdf) | [Лаб. 3](../../releases/latest/download/Lab_3.pdf) |
| [Лекція 10](../../releases/latest/download/Lecture_10.pdf) | [Лекція 11](../../releases/latest/download/Lecture_11.pdf) | [Лекція 12](../../releases/latest/download/Lecture_12.pdf) | [Лаб. 4](../../releases/latest/download/Lab_4.pdf) |
| [Лекція 13](../../releases/latest/download/Lecture_13.pdf) | [Лекція 14](../../releases/latest/download/Lecture_14.pdf) | [Лекція 15](../../releases/latest/download/Lecture_15.pdf) | [Лаб. 5](../../releases/latest/download/Lab_5.pdf) |

## 🗺️ Карта курсу

```mermaid
flowchart LR
    subgraph P1["Мікроконтролер і мова C"]
        direction TB
        L01["01 Вступ"] --> L02["02 Cortex-M4"] --> L03["03 Мова C"]
    end
    subgraph P2["Від тексту до пристрою"]
        direction TB
        L04["04 Компіляція"] --> L05["05 Компонування"] --> L06["06 Проєкт, налагодження"]
    end
    subgraph P3["Периферія"]
        direction TB
        L07["07 Тактування, GPIO"] --> L08["08 Переривання"] --> L09["09 Таймери"] --> L10["10 UART"] --> L11["11 SPI, I²C"] --> L12["12 АЦП, ЦАП, DMA"]
    end
    subgraph P4["Сигнали, архітектура, ШІ"]
        direction TB
        L13["13 Оброблення сигналів"] --> L14["14 Архітектура"] --> L15["15 ШІ"]
    end
    P1 --> P2 --> P3 --> P4
```

## 📚 Зміст

> Натисніть назву теми, щоб переглянути її на GitHub, або ▶️, щоб запустити в Binder чи Google Colab (без встановлення, у браузері).

### Частина 1 · мікроконтролер і мова C

| № | Тема | Ключові питання | Binder | Colab | Відео |
|:---:|---|---|:---:|:---:|:---:|
| **01** | [Програмно-апаратні засоби на мікроконтролерах. Сімейство STM32](Лекція_01_Вступ.ipynb) | програма й апаратура, сімейства STM32, плата NUCLEO, перша прошивка | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_01_%D0%92%D1%81%D1%82%D1%83%D0%BF.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_01_%D0%92%D1%81%D1%82%D1%83%D0%BF.ipynb) | [🎬](https://vim4all.github.io/video/stm32/01/) |
| **02** | [Архітектура ядра Arm Cortex-M4 і карта пам'яті](Лекція_02_Архітектура_Cortex_M4.ipynb) | регістри ядра, карта пам'яті, стек, Thumb-2, FPU, конвеєр | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_02_%D0%90%D1%80%D1%85%D1%96%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%B0_Cortex_M4.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_02_%D0%90%D1%80%D1%85%D1%96%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%B0_Cortex_M4.ipynb) | [🎬](https://vim4all.github.io/video/stm32/02/) |
| **03** | [Мова C для мікроконтролерів: біти, регістри, volatile](Лекція_03_Мова_C_для_мікроконтролерів.ipynb) | типи, бітові операції, структури регістрів, `volatile`, фіксована кома | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_03_%D0%9C%D0%BE%D0%B2%D0%B0_C_%D0%B4%D0%BB%D1%8F_%D0%BC%D1%96%D0%BA%D1%80%D0%BE%D0%BA%D0%BE%D0%BD%D1%82%D1%80%D0%BE%D0%BB%D0%B5%D1%80%D1%96%D0%B2.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_03_%D0%9C%D0%BE%D0%B2%D0%B0_C_%D0%B4%D0%BB%D1%8F_%D0%BC%D1%96%D0%BA%D1%80%D0%BE%D0%BA%D0%BE%D0%BD%D1%82%D1%80%D0%BE%D0%BB%D0%B5%D1%80%D1%96%D0%B2.ipynb) | [🎬](https://vim4all.github.io/video/stm32/03/) |

### Частина 2 · від тексту програми до пристрою

| № | Тема | Ключові питання | Binder | Colab | Відео |
|:---:|---|---|:---:|:---:|:---:|
| **04** | [Від тексту програми до машинного коду: компіляція та оптимізація](Лекція_04_Компіляція.ipynb) | препроцесор, асемблер, об'єктні файли, рівні оптимізації, попередження | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_04_%D0%9A%D0%BE%D0%BC%D0%BF%D1%96%D0%BB%D1%8F%D1%86%D1%96%D1%8F.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_04_%D0%9A%D0%BE%D0%BC%D0%BF%D1%96%D0%BB%D1%8F%D1%86%D1%96%D1%8F.ipynb) | [🎬](https://vim4all.github.io/video/stm32/04/) |
| **05** | [Компонування, карта пам'яті та запуск прошивки до main()](Лекція_05_Компонування_і_запуск.ipynb) | секції, сценарій компонування, `Reset_Handler`, стек і купа, hex і bin | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_05_%D0%9A%D0%BE%D0%BC%D0%BF%D0%BE%D0%BD%D1%83%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F_%D1%96_%D0%B7%D0%B0%D0%BF%D1%83%D1%81%D0%BA.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_05_%D0%9A%D0%BE%D0%BC%D0%BF%D0%BE%D0%BD%D1%83%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F_%D1%96_%D0%B7%D0%B0%D0%BF%D1%83%D1%81%D0%BA.ipynb) | [🎬](https://vim4all.github.io/video/stm32/05/) |
| **06** | [Проєкт STM32: CubeMX, CMake, HAL і налагодження](Лекція_06_Проєкт_та_налагодження.ipynb) | CubeMX, CMake, HAL і CMSIS, OpenOCD, GDB, аналіз HardFault | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_06_%D0%9F%D1%80%D0%BE%D1%94%D0%BA%D1%82_%D1%82%D0%B0_%D0%BD%D0%B0%D0%BB%D0%B0%D0%B3%D0%BE%D0%B4%D0%B6%D0%B5%D0%BD%D0%BD%D1%8F.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_06_%D0%9F%D1%80%D0%BE%D1%94%D0%BA%D1%82_%D1%82%D0%B0_%D0%BD%D0%B0%D0%BB%D0%B0%D0%B3%D0%BE%D0%B4%D0%B6%D0%B5%D0%BD%D0%BD%D1%8F.ipynb) | [🎬](https://vim4all.github.io/video/stm32/06/) |

### Частина 3 · периферія

| № | Тема | Ключові питання | Binder | Colab | Відео |
|:---:|---|---|:---:|:---:|:---:|
| **07** | [Система тактування та порти введення-виведення GPIO](Лекція_07_Тактування_та_GPIO.ipynb) | дерево тактування, PLL, режими виводів, кнопки | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_07_%D0%A2%D0%B0%D0%BA%D1%82%D1%83%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F_%D1%82%D0%B0_GPIO.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_07_%D0%A2%D0%B0%D0%BA%D1%82%D1%83%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F_%D1%82%D0%B0_GPIO.ipynb) | [🎬](https://vim4all.github.io/video/stm32/07/) |
| **08** | [Переривання та винятки: NVIC, EXTI, SysTick](Лекція_08_Переривання.ipynb) | пріоритети, зовнішні переривання, затримка обробки, спільні дані, брязкіт | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_08_%D0%9F%D0%B5%D1%80%D0%B5%D1%80%D0%B8%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_08_%D0%9F%D0%B5%D1%80%D0%B5%D1%80%D0%B8%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F.ipynb) | [🎬](https://vim4all.github.io/video/stm32/08/) |
| **09** | [Таймери: відлік часу, ШІМ, вимірювання частоти](Лекція_09_Таймери.ipynb) | переддільник і період, ШІМ, захоплення, вимірювання частоти | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_09_%D0%A2%D0%B0%D0%B9%D0%BC%D0%B5%D1%80%D0%B8.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_09_%D0%A2%D0%B0%D0%B9%D0%BC%D0%B5%D1%80%D0%B8.ipynb) | [🎬](https://vim4all.github.io/video/stm32/09/) |
| **10** | [Послідовний інтерфейс UART і протокол команд](Лекція_10_UART.ipynb) | кадр, швидкість, переривання, кільцевий буфер, розбір команд | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_10_UART.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_10_UART.ipynb) | [🎬](https://vim4all.github.io/video/stm32/10/) |
| **11** | [Інтерфейси SPI та I²C: під'єднання датчиків і радіомодулів](Лекція_11_SPI_та_I2C.ipynb) | режими SPI, адреси й підтвердження I²C, датчики, радіомодулі | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_11_SPI_%D1%82%D0%B0_I2C.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_11_SPI_%D1%82%D0%B0_I2C.ipynb) | [🎬](https://vim4all.github.io/video/stm32/11/) |
| **12** | [АЦП, ЦАП і прямий доступ до пам'яті (DMA)](Лекція_12_АЦП_ЦАП_DMA.ipynb) | дискретизація, час вибірки, синтез сигналу, кільцевий обмін DMA | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_12_%D0%90%D0%A6%D0%9F_%D0%A6%D0%90%D0%9F_DMA.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_12_%D0%90%D0%A6%D0%9F_%D0%A6%D0%90%D0%9F_DMA.ipynb) | [🎬](https://vim4all.github.io/video/stm32/12/) |

### Частина 4 · сигнали, архітектура та ШІ

| № | Тема | Ключові питання | Binder | Colab | Відео |
|:---:|---|---|:---:|:---:|:---:|
| **13** | [Цифрове оброблення сигналів на STM32](Лекція_13_Цифрове_оброблення_сигналів.ipynb) | фільтри, алгоритм Герцеля, ШПФ, FPU і фіксована кома, CORDIC | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_13_%D0%A6%D0%B8%D1%84%D1%80%D0%BE%D0%B2%D0%B5_%D0%BE%D0%B1%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%8F_%D1%81%D0%B8%D0%B3%D0%BD%D0%B0%D0%BB%D1%96%D0%B2.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_13_%D0%A6%D0%B8%D1%84%D1%80%D0%BE%D0%B2%D0%B5_%D0%BE%D0%B1%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%8F_%D1%81%D0%B8%D0%B3%D0%BD%D0%B0%D0%BB%D1%96%D0%B2.ipynb) | [🎬](https://vim4all.github.io/video/stm32/13/) |
| **14** | [Архітектура прошивки: автомати, RTOS, надійність і тестування](Лекція_14_Архітектура_прошивки.ipynb) | скінченні автомати, RTOS, сторожовий таймер, тести на комп'ютері | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_14_%D0%90%D1%80%D1%85%D1%96%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%B0_%D0%BF%D1%80%D0%BE%D1%88%D0%B8%D0%B2%D0%BA%D0%B8.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_14_%D0%90%D1%80%D1%85%D1%96%D1%82%D0%B5%D0%BA%D1%82%D1%83%D1%80%D0%B0_%D0%BF%D1%80%D0%BE%D1%88%D0%B8%D0%B2%D0%BA%D0%B8.ipynb) | [🎬](https://vim4all.github.io/video/stm32/14/) |
| **15** | [Штучний інтелект у розробленні програм для STM32](Лекція_15_ШІ_у_розробленні_прошивок.ipynb) | постановка завдання, перевірка коду, типові помилки моделей, агенти, безпека | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_15_%D0%A8%D0%86_%D1%83_%D1%80%D0%BE%D0%B7%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%96_%D0%BF%D1%80%D0%BE%D1%88%D0%B8%D0%B2%D0%BE%D0%BA.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B5%D0%BA%D1%86%D1%96%D1%8F_15_%D0%A8%D0%86_%D1%83_%D1%80%D0%BE%D0%B7%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%96_%D0%BF%D1%80%D0%BE%D1%88%D0%B8%D0%B2%D0%BE%D0%BA.ipynb) | [🎬](https://vim4all.github.io/video/stm32/15/) |

### 🧪 Лабораторні роботи

| № | Робота | Що досліджується | Binder | Colab |
|:---:|---|---|:---:|:---:|
| **1** | [Засоби розроблення, збирання проєкту та порти GPIO](Лб1_Засоби_розроблення_та_GPIO.ipynb) | збирання, регістри й HAL, світлодіоди та кнопка | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B11_%D0%97%D0%B0%D1%81%D0%BE%D0%B1%D0%B8_%D1%80%D0%BE%D0%B7%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%8F_%D1%82%D0%B0_GPIO.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B11_%D0%97%D0%B0%D1%81%D0%BE%D0%B1%D0%B8_%D1%80%D0%BE%D0%B7%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%8F_%D1%82%D0%B0_GPIO.ipynb) |
| **2** | [Система переривань і таймери STM32](Лб2_Переривання_і_таймери.ipynb) | EXTI, ШІМ, захоплення; сервоприводи, RGB, частотомір, далекомір | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B12_%D0%9F%D0%B5%D1%80%D0%B5%D1%80%D0%B8%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F_%D1%96_%D1%82%D0%B0%D0%B9%D0%BC%D0%B5%D1%80%D0%B8.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B12_%D0%9F%D0%B5%D1%80%D0%B5%D1%80%D0%B8%D0%B2%D0%B0%D0%BD%D0%BD%D1%8F_%D1%96_%D1%82%D0%B0%D0%B9%D0%BC%D0%B5%D1%80%D0%B8.ipynb) |
| **3** | [Обмін даними з комп'ютером через UART](Лб3_UART.ipynb) | протокол команд, керування пристроєм із лабораторної роботи 2 | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B13_UART.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B13_UART.ipynb) |
| **4** | [Введення та оброблення аналогових сигналів: АЦП, ЦАП, DMA](Лб4_АЦП_ЦАП_DMA.ipynb) | вимірювання й синтез сигналів, DMA | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B14_%D0%90%D0%A6%D0%9F_%D0%A6%D0%90%D0%9F_DMA.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B14_%D0%90%D0%A6%D0%9F_%D0%A6%D0%90%D0%9F_DMA.ipynb) |
| **5** | [Розроблення прошивки за допомогою штучного інтелекту](Лб5_Розроблення_з_ШІ.ipynb) | специфікація, генерування, тести й критичний огляд коду | [▶️](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD?labpath=%D0%9B%D0%B15_%D0%A0%D0%BE%D0%B7%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%8F_%D0%B7_%D0%A8%D0%86.ipynb) | [▶️](https://colab.research.google.com/github/vim4all/Lectures_STM32_programming/blob/main/%D0%9B%D0%B15_%D0%A0%D0%BE%D0%B7%D1%80%D0%BE%D0%B1%D0%BB%D0%B5%D0%BD%D0%BD%D1%8F_%D0%B7_%D0%A8%D0%86.ipynb) |

## 🧭 Як читати конспект

Код допоміжних графіків **згорнуто**; програми на C видно завжди. Змініть програму, виконайте комірку й подивіться, що змінилося. Для роботи повзунків виконайте всі комірки: *Run → Run All Cells*.

| Позначка | Значення | | Позначка | Значення |
|:---:|---|---|:---:|---|
| 🎯 | Мета вивчення розділу | | ✅ | Питання для самоперевірки |
| 📖 | Ключові поняття | | 📝 | Задачі для самостійного розв'язання |
| 🔬 | Інтерактивне моделювання | | ⚠️ | Типова помилка |
| ⚙️ | Прошивка в емуляторі | | 💡 | Цікаво знати |
| ⚡ | Практичне застосування | | 📌 | Підсумок розділу |

Найкоротший приклад:

```c
%%stm32 blink
#include "stm32g4xx.h"
int main(void) { /* … */ }
```

```python
mcu = Board(fw['blink']).run(ms=100)
scope(mcu, ['PA5'])
```

## 🚀 Запуск

**Онлайн:** натисніть [![Binder](https://mybinder.org/badge_logo.svg)](https://mybinder.org/v2/gh/vim4all/Lectures_STM32_programming/HEAD) — середовище з компілятором збереться автоматично (перший запуск триває кілька хвилин).

**Google Colab:** натисніть ▶️ у колонці Colab. Перша комірка зошита сама встановить компілятор і завантажить файли курсу; потрібен обліковий запис Google.

**Локально** (Linux / WSL):

```bash
git clone https://github.com/vim4all/Lectures_STM32_programming.git
cd Lectures_STM32_programming
sudo apt install $(grep -v '^#' apt.txt)      # компілятор для Arm та інструменти
pip install -r requirements.txt jupyterlab
jupyter lab
```

**На платі NUCLEO-G431RB** (докладно — у [firmware/README.md](firmware/README.md)):

```bash
cd firmware
./install_toolchain.sh          # один раз
./run_app.sh labs/lab1 flash    # зібрати й записати
```

<details>
<summary><b>🛠️ Для викладача: генерація та перевірка конспектів</b></summary>

Зошити генеруються сценаріями з `tools/build/` (`nbgen.py` — спільний шаблон, `LNN.py` — лекція, `LabN.py` — лабораторна робота): сценарій збирає зошит, виконує його та зберігає з результатами.

```bash
tools/build/run.sh L07 Lab1                # перегенерувати й виконати
python tests/test_sim.py                   # тести емулятора
python tools/check_notebooks.py            # посилання + виконання всіх комірок
python tools/check_notebooks.py --no-exec  # лише посилання (швидко)
python tools/regenerate_pdfs.py            # усі PDF -> pdf/ (потрібні xelatex і pandoc)
git tag v1.0.0 && git push origin v1.0.0   # GitHub Actions збере PDF і створить реліз
```

```
Лекція_NN_*.ipynb, Лб*_*.ipynb   лекції 1–15 і лабораторні роботи 1–5
Глосарій.md                      українсько-англійський словник термінів
stm32/                           емулятор STM32G431RB, збирання прошивок, графіки
firmware/                        проєкт для плати: HAL, course/, labs/
tests/                           тести емулятора
tools/                           генерація зошитів, перевірка, експорт у PDF
```

</details>

## 📖 Рекомендована література

1. STMicroelectronics. RM0440: STM32G4 series advanced Arm-based 32-bit MCUs. Reference manual.
2. STMicroelectronics. PM0214: STM32 Cortex-M4 MCUs and MPUs programming manual.
3. STMicroelectronics. DS12589: STM32G431x6/x8/xB datasheet.
4. Yiu J. The Definitive Guide to ARM Cortex-M3 and Cortex-M4 Processors. — 3rd ed. — Newnes, 2013.
5. Kernighan B. W., Ritchie D. M. The C Programming Language. — 2nd ed. — Prentice Hall, 1988.

## 🎓 Інші курси

- [Основи силової електроніки](https://github.com/vim4all/Lectures_Power_electronics)
- [Електронні прилади та мікроелектроніка](https://github.com/vim4all/Lectures_Electronic_devices)
- [Основи радіоелектроніки](https://github.com/vim4all/Lectures_Basics_of_radio_electronics_in_Ukrainian)
- [Схемотехніка радіотехнічних пристроїв](https://github.com/vim4all/Lectures_Schematics_of_radio_technical-devices_in_Ukrainian)
- [MicroPython на ESP32](https://github.com/vim4all/Lectures_MicroPython_for_ESP32)
- [Використання онлайн-інструментів на базі Python](https://github.com/vim4all/Jupyter_workshop): воркшоп з інструментів, на яких побудовано конспекти

## 📝 Як цитувати

> Пахалюк Б. П. Проєктування програмно-апаратних засобів радіотехнічних систем : інтерактивний конспект лекцій і лабораторні роботи. Чернігів : НУ «Чернігівська політехніка», 2026.

Файл [`CITATION.cff`](CITATION.cff) містить ті самі дані для GitHub.

## 📄 Ліцензія

Матеріали курсу поширюються за ліцензією [Creative Commons Attribution 4.0 International (CC BY 4.0)](LICENSE). Тека `firmware/` побудована на [STM32_C_Template](https://github.com/vim4all/STM32_C_Template) (MIT, `firmware/LICENSE`); бібліотеки HAL і CMSIS у `firmware/Drivers/` мають власні ліцензії STMicroelectronics та Arm.

---

<div align="center">

*Конспект підготовлено: [Пахалюк Богдан Петрович](https://vim4all.github.io), НУ «Чернігівська політехніка»*

</div>

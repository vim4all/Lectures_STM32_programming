# 🔧 Прошивки курсу для плати NUCLEO-G431RB

Тека побудована на шаблоні [STM32_C_Template](https://github.com/vim4all/STM32_C_Template) (CubeMX, CMake, OpenOCD). До нього додано спільні функції курсу та приклади лабораторних робіт. Зошити компілюють **ті самі файли** й виконують їх в емуляторі.

## Встановлення (один раз)

Linux (Debian, Ubuntu) або WSL:

```bash
./install_toolchain.sh
```

Сценарій установлює компілятор `arm-none-eabi-gcc`, CMake, Ninja, OpenOCD і GDB. У Windows можна скористатися WSL або Dev Container; покрокову інструкцію наведено в [описі шаблону](https://github.com/vim4all/STM32_C_Template#readme).

## Збирання та запис

```bash
./run_app.sh labs/lab1          # лише зібрати: build/app/lab1/app.elf
./run_app.sh labs/lab1 flash    # зібрати й записати через ST-Link
./run_terminal.sh               # термінал COM-порту, 115200 бод
```

**Ваша програма:** створіть теку, наприклад `labs/my/`, покладіть у неї `main.c` (текст комірки `%%stm32` без першого рядка) та виконайте `./run_app.sh labs/my flash`. Якщо файлів `.c` кілька, збираються всі.

Для збирання без оптимізації та зручного налагодження: `BUILD_TYPE=Debug ./run_app.sh labs/my flash`.

## Що де лежить

| Шлях | Призначення |
|---|---|
| `labs/labN/main.c` | розв'язаний приклад лабораторної роботи N |
| `course/` | `clock_170mhz()`, `console_init()`, `printf` через USART2 |
| `app/`, `run_app.sh` | збирання програми з довільної теки |
| `Core/`, `STM32_C_Template.ioc`, `run_build.sh`, `run_flash.sh`, `run_debug.sh` | оригінальний проєкт шаблону (лекція 6) |
| `Drivers/` | CMSIS і HAL від STMicroelectronics та Arm |
| `startup_stm32g431xx.s`, `STM32G431XX_FLASH.ld` | код запуску та сценарій компонування (лекція 5) |

Програми, написані лише на регістрах, працюють на частоті 16 МГц (HSI після скидання), доки самі не ввімкнуть PLL.

## Ліцензії

Код шаблону — MIT ([LICENSE](LICENSE)). Файли в `Drivers/` мають власні ліцензії, зазначені в їхніх теках.

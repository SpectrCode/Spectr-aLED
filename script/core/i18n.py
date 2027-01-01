"""
Internationalization (i18n) — language selection for both toolkits.

Design:
  * English is the source language: every UI string is keyed by its English
    text (gettext style), so `t("Save Default")` works everywhere without
    inventing key names.
  * The Ukrainian table below translates the English source. Terms that are
    project terminology (HDR, SDR, PQ, DDP, E1.31/sACN, WLED, LED, LUT,
    gamma curves naming where used as a label, brand names, units) stay in
    English by design.
  * Persistence: a tiny independent JSON (ui_language.json) next to the app
    config, so the language is applied at boot BEFORE any window is built.
  * Tkinter applies translations live by walking the widget tree
    (gui/tk_i18n.py registers a listener here).
  * PySide6/QML reads the `ui_map()` snapshot through the QtBridge `L`
    property (notify = languageChanged), so every QML binding
    `bridge.L["..."]` re-evaluates on switch.
"""

import json
import os
import threading

# ------------------------------------------------------------------ basics
DEFAULT_LANGUAGE = "en"
SUPPORTED_LANGUAGES = ("en", "uk")
LANGUAGE_NAMES = {
    "en": "English",
    "uk": "Українська",
}

# ------------------------------------------------------------------- table
# English source -> Ukrainian. Keys are matched EXACTLY (they include emoji,
# spacing and punctuation as written in the code). Absent key = no
# translation (the English source is shown). HDR/SDR/PQ/DDP/E1.31/WLED/
# LUT/USDT terminology is intentionally kept untranslated inside values.
_UK = {
    # ---- brand / technical identities (kept as-is on purpose) ----
    "Spectr aLED": "Spectr aLED",
    "Tkinter": "Tkinter",
    "PySide6": "PySide6",
    "PQ": "PQ",
    "HDR": "HDR",
    "SDR": "SDR",
    "HDR PQ": "HDR PQ",
    "DDP": "DDP",
    "E1.31 sACN": "E1.31 sACN",
    "sACN": "sACN",
    "WLED": "WLED",
    "LUT": "LUT",
    "USDT TRC20": "USDT TRC20",
    "FP16": "FP16",
    "FP32": "FP32",
    "fp16": "fp16",
    "fp32": "fp32",
    "RGB": "RGB",
    "RGB / HEX": "RGB / HEX",
    "ver. 1.0.3": "вер. 1.0.3",
    "0.00A / 0.0W": "0.00А / 0.0Вт",
    "192.168.1.100": "192.168.1.100",
    "English": "English",
    "Українська": "Українська",

    # ---- main window (Tk) ----
    "📺 Monitor": "📺 Монітор",
    "⚡ FPS": "⚡ FPS",
    " 🎥 Capture": " 🎥 Захват",
    " ⚡ Power": " ⚡ Живлення",
    "Stream 1": "Потік 1",
    "Stream 2": "Потік 2",
    "Stream": "Потік",
    "OFF": "ВИКЛ",
    "W:": "Ш:",
    "H:": "В:",
    "Apply": "Застосувати",
    "👁 Preview": "👁 Перегляд",
    "Preview": "Перегляд",
    "🔧 Calibration": "🔧 Калібрування",
    "Calib. On": "Каліб. увімк.",
    "Active Stream Settings:": "Налаштування активного потоку:",
    " 📷 SDR - Color Correction": " 📷 SDR — корекція кольору",
    " ☀️ HDR - Color Correction": " ☀️ HDR — корекція кольору",
    "Brightness:": "Яскравість:",
    "Gamma On": "Гамма увімк.",
    "Gamma:": "Гамма:",
    "Saturation On": "Насич. увімк.",
    "Saturation:": "Насиченість:",
    "Gamma Mode:": "Режим гами:",
    "Custom (S1/S2)": "Користувацька (S1/S2)",
    "🎨 Custom Gamma S1": "🎨 Користувацька гама S1",
    "🎨 Custom Gamma S2": "🎨 Користувацька гама S2",
    "🎨 PQ Curve Editor S1": "🎨 Редактор кривої PQ S1",
    "🎨 PQ Curve Editor S2": "🎨 Редактор кривої PQ S2",
    "Light mapping": "Легкий тонмапінг",
    "HDR Mode:": "Режим HDR:",
    "Gamma": "Гамма",
    "Peak (only gamma mod):": "Пік (лише режим гами):",
    " 📊 Information": " 📊 Інформація",
    "Waiting for metrics...": "Очікування метрик...",
    "Capture": "Захват",
    "Pipeline": "Конвеєр",
    "HDR Avg": "HDR Сер.",
    "HDR Peak": "HDR Пік",
    "HDR Avg: 0 nits": "HDR Сер.: 0 нит",
    "HDR Peak: 0 nits": "HDR Пік: 0 нит",
    "HDR Avg: SDR": "HDR Сер.: SDR",
    "HDR Peak: SDR": "HDR Пік: SDR",
    "Support the Developer": "Підтримати розробника",
    "Copy Wallet Address": "Скопіювати адресу гаманця",
    " ⚙ Configuration": " ⚙ Конфігурація",
    "💾 Save Default": "💾 Зберегти типово",
    "📂 Load from Memory": "📂 З пам'яті",
    "💾 Save As": "💾 Зберегти як",
    "📂 Load from File": "📂 Зі файла",
    " 🌐 Global Settings": " 🌐 Глобальні налаштування",
    "⚙ Global Settings": "⚙ Глобальні налаштування",
    " ⚡ Optimization": " ⚡ Оптимізація",
    "⚙ Shader Optimizer": "⚙ Шейдер-оптимізатор",
    " 🔔 Update": " 🔔 Оновлення",
    "✓ Check Updates": "✓ Перевірити оновлення",
    " 🗺 Mapping": " 🗺 Маппінг",
    "🗺 Mapping": "🗺 Маппінг",
    "🗺 Temp Map": "🗺 Темп. мапа",
    "⚙ Settings": "⚙ Налаштування",
    "🔍 Scan": "🔍 Сканувати",
    "➕ Add": "➕ Додати",
    "WLED Devices:": "Пристрої WLED:",

    # ---- Global Settings window ----
    "Global Settings": "Глобальні налаштування",
    "UI Framework": "Фреймворк UI",
    "Switch the interface between Tkinter and PySide6 in place.\n":
        "Перемкніть інтерфейс між Tkinter і PySide6 без перезапуску.\n",
    "* Switching...": "* Перемикання...",
    "● Active backend: PySide6 (Qt 6.11)": "● Активний бекенд: PySide6 (Qt 6.11)",
    "● Active backend: Tkinter": "● Активний бекенд: Tkinter",
    "! Hot-swap unavailable: ": "! Гаряче перемикання недоступне: ",
    "! Switch refused (backend unavailable)": "! Перемикання відхилено (бекенд недоступний)",
    "Language": "Мова",
    "Interface language — applied immediately in Tkinter and PySide6.\n":
        "Мова інтерфейсу — застосовується миттєво у Tkinter і PySide6.\n",

    # ---- tray menus ----
    "Show": "Показати",
    "Switch UI": "Змінити UI",
    "Switch to Tkinter": "Перемкнути на Tkinter",
    "Switch to PySide6": "Перемкнути на PySide6",
    "Exit": "Вихід",
    "Sdr": "SDR",
    "Hdr": "HDR",
    "Hdrpq": "HDR PQ",
    "Wled": "WLED",

    # ---- window titles ----
    "Confirm": "Підтвердження",
    "Custom Gamma S1 - Curve Editor": "Користувацька гама S1 — редактор кривої",
    "Custom Gamma S2 - Curve Editor": "Користувацька гама S2 — редактор кривої",
    "LED Calibration (Stream 1)": "Калібрування LED (потік 1)",
    "LED Calibration (Stream 2)": "Калібрування LED (потік 2)",
    "LED Matrix Mapping": "Маппінг LED-матриці",
    "PQ Curve Editor (Stream 1)": "Редактор кривої PQ (потік 1)",
    "PQ Curve Editor (Stream 2)": "Редактор кривої PQ (потік 2)",
    "Shader Optimization": "Оптимізація шейдерів",
    "Save default config?": "Зберегти типову конфігурацію?",

    # ---- optimization window ----
    "⚙  Shader Optimization": "⚙  Оптимізація шейдерів",
    "Precision per task": "Точність за задачами",
    "Pixel Limit (source pixel limit)": "Ліміт пікселів (обмеження вихідних пікселів)",
    "If the image exceeds the limit, some pixels are skipped.\n":
        "Якщо зображення перевищує ліміт, частина пікселів пропускається.\n",
    "Coordinate Calculation Mode": "Режим розрахунку координат",
    "Once (cached)": "Один раз (кеш)",
    "Every frame (recalculate)": "Щокадру (перерахунок)",
    "Separable 2-Pass Pipeline": "Сепарабельний 2-прохідний конвеєр",
    "Eliminates warp divergence with non-proportional scale.\n":
        "Усуває warp divergence за непропорційної шкали.\n",
    "⚡ Fast": "⚡ Швидко",
    "🌊 Smooth": "🌊 Плавний",

    # ---- LED / power settings window, thermal ----
    "⚠ High static brightness may cause LED overheating ⚠":
        "⚠ Висока статична яскравість може призвести до перегріву LED ⚠",
    "LED supply voltage": "Напруга живлення LED",
    "Background heat simulation is running": "Фонова симуляція нагріву: активна",
    "Background heat simulation is paused": "Фонова симуляція нагріву: пауза",
    "Overheat protection is disabled": "Захист від перегріву вимкнено",
    "Power limiting is disabled": "Обмеження потужності вимкнено",
    "Stream is off or has no WLED modules": "Потік вимкнено або немає модулів WLED",
    "Limit (W)": "Ліміт (Вт)",
    "Enable": "Увімкнути",
    "Enabled": "Увімк.",
    "Yes": "Так",
    "No": "Ні",
    "Mode": "Режим",
    "Mode:": "Режим:",

    # ---- calibration windows / LUT ----
    "BRIGHT": "ЯСКРАВ.",
    "COLOR WHEEL": "КОЛО КОЛЬОРІВ",
    "PREVIEW": "ПЕРЕГЛЯД",
    "Use external LUT": "Використовувати зовнішню LUT",
    "LUT Size:": "Розмір LUT:",
    "Auto interp. HDR→256": "Авто-інтерп. HDR→256",
    "Auto interp. SDR→256": "Авто-інтерп. SDR→256",
    "📂 Load HDR LUT": "📂 Завантажити LUT HDR",
    "📂 Load SDR LUT": "📂 Завантажити LUT SDR",
    "🔄 Reset": "🔄 Скинути",
    "💾 Save": "💾 Зберегти",
    "📂 Load": "📂 Завантажити",

    # ---- custom gamma / PQ editors ----
    "Mono": "Моно",
    "Bias:": "Зсув:",
    "Curv:": "Крива:",
    "Curve Strength:": "Сила кривої:",
    "Shadow Bias:": "Зсув тіней:",

    # ---- Qt shell: nav rail / pages ----
    "SDR correction": "SDR-корекція",
    "HDR tone mapping": "Тонмапінг HDR",
    "Signal source": "Джерело сигналу",
    "Correction": "Корекція",
    "Mapping": "Маппінг",
    "Power": "Живлення",
    "Settings": "Налаштування",
    "Info": "Інфо",
    "Save Default": "Зберегти типово",
    "Load Default": "Типова конфіг.",
    "Update": "Оновлення",
    "Custom Gamma": "Користувацька гама",
    "Preview S": "Перегляд S",

    # ---- Qt shell: common page text ----
    "Interface, configuration file and shader pipeline":
        "Інтерфейс, файл конфігурації та шейдерний конвеєр",
    "Global": "Загальні",
    "Interface": "Інтерфейс",
    "Quick launch": "Швидкий запуск",
    "Instant start": "Миттєвий запуск",
    "Processing": "Обробка",
    "Frame pipeline backend - CPU or D3D11 GPU (fp32)":
        "Бекенд конвеєра обробки — CPU або D3D11 GPU (fp32)",
    "Switch UI framework in place (workers keep running)":
        "Перемкнути фреймворк UI без перезапуску (воркери продовжать роботу)",
    "Active backend: PySide6 (Qt 6.11)": "Активний бекенд: PySide6 (Qt 6.11)",
    "Active backend: Tkinter": "Активний бекенд: Tkinter",
    "Appearance": "Вигляд",
    "Theme": "Тема",
    "Dark": "Темна",
    "Light": "Світла",
    "System": "Системна",
    "Motion": "Анімації",
    "Full": "Повні",
    "Reduced": "Зменшені",
    "Backdrop": "Фон",
    "Backdrop style": "Стиль фону",
    "Mesh": "Меж",
    "Glow": "Сяйво",
    "Film grain": "Плівкове зерно",
    "Glass bars": "Скляні панелі",
    "Custom title bar": "Власний заголовок вікна",
    "Page shader auras": "Аури сторінок (шейдери)",
    "Palette": "Палітра",
    "Preset": "Пресет",
    "Accent studio": "Студія акценту",
    "Back to preset accent": "Повернути акцент пресету",
    "Live preview": "Живий перегляд",
    "Accent": "Акцент",
    "Config": "Конфіг.",
    "Save As…": "Зберегти як…",
    "Load From File…": "Зі файла…",
    "Save configuration": "Зберегти конфігурацію",
    "Load configuration": "Завантажити конфігурацію",
    "Path copied": "Шлях скопійовано",
    "About": "Про застосунок",
    "Compute precision": "Точність обчислень",
    "Pixel limit": "Ліміт пікселів",
    "Unlimited": "Безмежно",
    "Coordinate recalculation": "Перерахунок координат",
    "Once": "Раз",
    "Every frame": "Щокадру",
    "Separable mapping": "Сепарабельний маппінг",
    "Active": "Активний",
    "Disabled": "Вимкнено",
    "Push to DLL": "Надіслати в DLL",
    "Every change above is already applied live.":
        "Кожна зміна вище вже застосована наживо.",
    "Switching interface…": "Перемикання інтерфейсу…",
    "64-point curves per stream (S1 above S2, K9)":
        "64-точкові криві на потік (S1 над S2, K9)",
    "PQ transfer curve per stream (S1 above S2, K9)":
        "PQ-крива на потік (S1 над S2, K9)",
    "GPU screen-to-LED pipeline  ·  2 streams  ·  real-time":
        "Конвеєр GPU екран→LED  ·  2 потоки  ·  реального часу",
    "Per-stream brightness, gamma and saturation":
        "Яскравість, гама та насиченість на потік",
    "Per-stream correction and HDR output mode":
        "Корекція на потік та режим виводу HDR",
    "Source monitor, output sizes and per-stream modes":
        "Монітор джерела, розміри виводу та режими потоків",
    "DDP / E1.31 modules and live power":
        "Модулі DDP / E1.31 та живлення наживо",
    "Live consumption, thermal map and LED settings":
        "Споживання наживо, теплова мапа та налаштування LED",
    "Zone coefficients and external CUBE LUTs, per stream":
        "Коефіцієнти зон та зовнішні CUBE LUT, на потік",
    "Versions, metrics, signal and pipeline status":
        "Версії, метрики, сигнал і стан конвеєра",
    # ---- Qt pages: capture ----
    "Source monitor": "Монітор джерела",
    "Resolution": "Роздільність",
    "Aspect": "Співвідношення",
    "Enable stream": "Увімкнути потік",
    "Output mode": "Режим виводу",
    "Fullscreen (double click / F11)": "Повноекранно (подвійний клік / F11)",
    "Color in a floating window": "Колір у плаваючому вікні",
    "Close preview (Esc)": "Закрити перегляд (Esc)",

    # ---- Qt pages: SDR / HDR / gamma / PQ ----
    "Brightness": "Яскравість",
    "Gamma source": "Джерело гами",
    "Output tone curve": "Тонована крива виводу",
    "Clip nits": "Clip nits",
    "Available in Standard gamma mode only": "Доступно лише в режимі «Стандартна гама»",
    "Avg": "Сер.",
    "Peak": "Пік",
    "Avg nits": "Сер. nits",
    "Peak nits": "Пік nits",
    "Live nits": "Nits наживо",
    "Bias": "Зсув",

    # ---- Qt pages: calibration ----
    "Calibration": "Калібрування",
    "Calibration On": "Калібрування увімк.",
    "External LUT": "Зовнішня LUT",
    "LUT size": "Розмір LUT",
    "Interp to 256": "Інтерп. до 256",
    "Load LUT": "Завантажити LUT",
    "Select an external .npy / .cube LUT": "Виберіть зовнішню LUT .npy / .cube",
    "Zone size": "Розмір зони",
    "Reset": "Скинути",

    # ---- Qt pages: mapping ----
    "LED matrix layout - line mode, shared autosave with the classic window":
        "Розкладка LED-матриці — лінійний режим, спільний автосейв із класичним вікном",
    "Rows": "Рядки",
    "Cols": "Стовпці",
    "Cell": "Комірка",
    "Undo": "Скасувати",
    "Undo last segment / point": "Скасувати останній сегмент / точку",
    "Clear all segments and delete the autosave file":
        "Очистити всі сегменти та видалити файл автосейву",
    "Removes all segments and deletes the autosave file.":
        "Видаляє всі сегменти та файл автосейву.",
    "Reset mapping?": "Скинути маппінг?",
    "Import 'number: row,col' text (each point standalone)":
        "Імпорт тексту 'номер: рядок,стовпець' (кожна точка окремо)",
    "Export as 'number: row,col' text (Tk format)":
        "Експорт як текст 'номер: рядок,стовпець' (формат Tk)",
    "Left click: first point, then second point (line mode).\n":
        "Лівий клік: перша точка, потім друга (лінійний режим).\n",
    "Waiting for point B": "Очікування точки B",
    "Reassign to the other stream": "Перепризначити іншому потоку",
    "Cycle stream / pause / off": "Цикл: потік / пауза / вимк.",
    "Flip DDP / E1.31 (sACN)": "Змінити DDP / E1.31 (sACN)",
    "Rail position and state routing are live; ": "Розташування рейки та маршрутизація станів наживо; ",

    # ---- Qt pages: WLED ----
    "Add device": "Додати пристрій",
    "Add": "Додати",
    "Scan": "Сканувати",
    "Discovered: ": "Знайдено: ",
    "Remove": "Видалити",
    "Test": "Тест",
    "Load Mapping": "Завантажити маппінг",
    "Open in browser": "Відкрити у браузері",
    "Color": "Колір",
    "Color panel - press Color on a device":
        "Панель кольору — натисніть Колір на пристрої",
    "Color wheel — base": "Кольорове коло — база",
    "Default color": "Типовий колір",
    "Default to all": "Типово для всіх",
    "Apply to all": "Застосувати до всіх",
    "Modules (": "Модулі (",
    "No modules yet": "Модулів ще немає",
    "WLED Color - ": "Колір WLED — ",
    "Color:": "Колір:",
    "Modules": "Модулі",

    # ---- Qt pages: power ----
    "Power & heat": "Живлення й нагрів",
    "Power limit": "Ліміт потужності",
    "Auto-dim the whole stream above the watt limit":
        "Автозатемнення всього потоку понад ліміт Вт",
    "Power limit x": "Ліміт потужності x",
    "Overheat protection": "Захист від перегріву",
    "Per-zone dimming from the thermal map": "Затемнення по зонах із теплової мапи",
    "Thermal map calculation": "Розрахунок теплової мапи",
    "Background heat simulation driving the map and protection":
        "Фонова симуляція нагріву живить мапу та захист",
    # ---- Power > Settings tab (Tk LED-settings window parity) ----
    "Crystal Current (mA)": "Струм кристала (мА)",
    "Red": "Червоний",
    "Green": "Зелений",
    "Blue": "Синій",
    "LED Driver IC (mA)": "IC-драйвер LED (мА)",
    "Consumption per LED": "Споживання на LED",
    "LED Voltage": "Напруга LED",
    "Crystal Efficiency (%)": "ККД кристала (%)",
    "Losses": "Втрати",
    "PSU and wire losses, %": "Втрати БЖ і проводів, %",
    "Power Limit": "Ліміт потужності",
    "Brightness drops automatically when the power limit is exceeded":
        "Яскравість автоматично знижується при перевищенні ліміту потужності",
    "LED Density": "Густина LED",
    "Along width (LED/m)": "Вздовж ширини (LED/м)",
    "Along height (LED/m)": "Вздовж висоти (LED/м)",
    "Environment": "Середовище",
    "Air temperature (°C)": "Температура повітря (°C)",
    "Temp Map": "Темп. мапа",
    "Calculation": "Розрахунок",
    "Overheat Protection": "Захист від перегріву",
    "Dimming starts at (°C)": "Початок затемнення (°C)",
    "Min brightness (%)": "Мін. яскравість (%)",
    "Zone size (LEDs/zone)": "Розмір зони (LED/зону)",
    "Min brightness at (°C)": "Мін. яскравість при (°C)",
    "Reads the zone temperatures from the live Temp Map: brightness ramps "
    "LINEARLY from 100 % (at the \"starts at\" temperature) down to the "
    "minimum allowed value (at the \"min at\" temperature). Zone size — LED "
    "block per zone (1 = 1×1 pixel). No dimming while the map is still cold":
        "Читає температури зон із живої Темп. мапи: яскравість лінійно "
        "знижується від 100 % (за температури «початку затемнення») до "
        "мінімальної дозволеної (за температури «мін. яскравість при»). "
        "Розмір зони — блок LED на зону (1 = 1×1 піксель). Без затемнення, "
        "поки мапа ще холодна",
    "Current Values": "Поточні значення",
    "Max temp": "Макс. t°",
    "Max temperature": "Максимальна температура",
    "Min brightness, %": "Мін. яскравість, %",
    "LED voltage, V": "Напруга LED, В",
    "Losses, %": "Втрати, %",
    "Density H, /m": "Густина В, /м",
    "Density W, /m": "Густина Ш, /м",
    "Eff R, %": "ККД R, %",
    "Eff G, %": "ККД G, %",
    "Eff B, %": "ККД B, %",
    "Red, mA": "Черв., мА",
    "Green, mA": "Зел., мА",
    "Blue, mA": "Син., мА",
    "MCU, mA": "MCU, мА",
    "Ambient, C": "Сер. середовище, °C",
    "Current": "Струм",
    "Consumption": "Споживання",
    "LEDs": "LED",
    "S1 current": "Струм S1",
    "S2 current": "Струм S2",
    "S1 power": "Потужність S1",
    "S2 power": "Потужність S2",
    "Max temp S1": "Макс. t° S1",
    "Max temp S2": "Макс. t° S2",
    "Thermal Map — Stream ": "Теплова мапа — потік ",
    "Thermal map (embedded)": "Теплова мапа (вбудована)",
    "Thermal Map window": "Вікно теплової мапи",
    "Thermal model not running": "Теплова модель не запущена",
    "OVERHEAT": "ПЕРЕГРІВ",
    "OVERHEAT PROTECTION ACTIVE": "ЗАХИСТ ВІД ПЕРЕГРІВУ АКТИВНИЙ",
    "Reset (cool down)": "Скинути (охолодження)",
    "Open the same map in a floating window":
        "Відкрити цю мапу у плаваючому вікні",
    "Max temp, C": "Макс. t°, °C",

    # ---- Qt pages: info ----
    "Versions": "Версії",
    "Backend": "Бекенд",
    "Uptime": "Час роботи",
    "Pipeline status": "Стан конвеєра",
    "Signal": "Сигнал",
    "DDP out": "Вихід DDP",
    "DDP S1 / S2": "DDP S1 / S2",
    "sACN universes in use: ": "Універси sACN: ",
    "sACN S1 / S2": "sACN S1 / S2",
    "Proc S1": "Обробка S1",
    "Proc S2": "Обробка S2",
    "Prev frames S1": "Кадри перегляду S1",
    "Prev frames S2": "Кадри перегляду S2",
    "Latency": "Затримка",
    "FPS": "FPS",
    "Config:": "Конфіг.:",
    "Click to copy full diagnostics": "Клікніть, щоб скопіювати всю діагностику",
    "GPU screen-to-LED pipeline": "Конвеєр GPU екран→LED",
    # license notices on the Info page (LGPLv3 §4 c prominent notice)
    "Qt / LGPL": "Qt / LGPL",
    "This product uses the Qt toolkit (Qt 6 / PySide6), © The Qt Company Ltd. and contributors, distributed under the GNU Lesser General Public License version 3 (LGPLv3). Full license texts and Qt third-party notices: LICENSES folder of the installation directory.":
        "Цей продукт використовує набір інструментів Qt (Qt 6 / PySide6), "
        "© The Qt Company Ltd. та контрибʼютори, поширюється за ліцензією "
        "GNU Lesser General Public License версії 3 (LGPLv3). Повні тексти "
        "ліцензій і нотатки про сторонні компоненти Qt — у папці LICENSES "
        "каталога встановлення.",
    "You may replace the Qt libraries with your own interface-compatible Qt 6 build: they are shipped as separate shared libraries in the _internal/PySide6 folder of the installation directory.":
        "Ви можете замінити бібліотеки Qt на власну сумісну за інтерфейсом "
        "збірку Qt 6: вони постачаються окремими динамічними бібліотеками "
        "у папці _internal/PySide6 каталога встановлення.",
    "Corresponding sources of the LGPL libraries are available free of charge — see LICENSES/SOURCE_ACCESS.md.":
        "Відповідні початкові коди LGPL-бібліотек доступні безкоштовно — "
        "див. LICENSES/SOURCE_ACCESS.md.",
    "License": "Ліцензія",
    "Spectr aLED application code is distributed under the Apache License 2.0 (LICENSE, NOTICE). All third-party libraries keep their own licenses — see THIRD-PARTY-NOTICES.txt and the LICENSES folder.":
        "Код застосунку Spectr aLED поширюється за ліцензією Apache License "
        "2.0 (LICENSE, NOTICE). Усі сторонні бібліотеки зберігають власні "
        "ліцензії — див. THIRD-PARTY-NOTICES.txt і папку LICENSES.",

    # ---- Qt misc ----
    "Type": "Тип",
    "Curve": "Крива",
    "Scale mode:": "Режим масштабу:",
    "Preview ": "Перегляд ",
    "Nothing here yet": "Тут поки порожньо",
    "Page": "Сторінка",
    "App": "Застосунок",
    "Scaffold": "Каркас",
    "128": "128",
    "3.0": "3.0",
    "nits scale:": "шкала nits:",
    "min": "мін",
    "max": "макс",
    "x": "x",

    # ---- toasts / dialogs (Python-emitted, looked up in QML too) ----
    "Default config saved": "Типову конфігурацію збережено",
    "Default config save failed": "Не вдалося зберегти типову конфігурацію",
    "Default config loaded": "Типову конфігурацію завантажено",
    "No settings in file": "У файлі немає налаштувань",
    "Update page opened in browser": "Сторінку оновлення відкрито в браузері",
    "Scanning WLED devices…": "Сканування пристроїв WLED…",
    "Calibration applied to stream ": "Калібрування застосовано до потоку ",
    "Calibration reset to 1.0 on stream ": "Калібрування скинуто до 1.0 на потоці ",
    "LUT loaded: ": "LUT завантажено: ",
    "Unsupported LUT format": "Непідтримуваний формат LUT",
    "Color applied to all modules": "Колір застосовано до всіх модулів",
    "Shader params pushed to DLL": "Параметри шейдера надіслано в DLL",
    "Thermal map reset (cool down) ": "Теплову мапу скинуто (охолодження) ",
    "Language changed": "Мову змінено",
    "Nothing to undo": "Немає чого скасувати",
    "Copied": "Скопійовано",

    # ---- Qt shell headers / chrome (Shell.qml maps) ----
    "HDR PQ curves": "Криві HDR PQ",
    "WLED devices": "Пристрої WLED",
    "Power / Temperatures": "Живлення / Температури",
    "Curve editor": "Редактор кривої",
    "Profiles": "Профілі",
    "Layout": "Розкладка",
    "Network": "Мережа",
    "Live telemetry": "Телеметрія наживо",
    "Application": "Застосунок",
    "Diagnostics": "Діагностика",
    "Minimize": "Згорнути",
    "Close": "Закрити",
    "Alt+D": "Alt+D",
    "S1 ": "S1 ",
    "S2 ": "S2 ",
    "pipeline ": "конвеєр ",
    "Config: ": "Конфіг.: ",
    "Proc S1 ": "Обробка S1 ",
    "Proc S2 ": "Обробка S2 ",
    "Preview S1": "Перегляд S1",
    "Preview S2": "Перегляд S2",
    "High static brightness may cause LED overheating":
        "Висока статична яскравість може призвести до перегріву LED",
    "Interface language — applied immediately in both toolkits.":
        "Мова інтерфейсу — застосовується миттєво в обох інструментах.",

    # ---- Qt pages: combos / captions without curated entries ----
    "adaptive": "адаптивно",
    "full": "повне",
    "16:9": "16:9",
    "21:9": "21:9",
    "4:3": "4:3",
    "2.39:1": "2.39:1",
    "2:1": "2:1",
    "144": "144",
    "120": "120",
    "60": "60",
    "30": "30",
    "24": "24",
    "Matrix": "Матриця",
    "Ambilight 3%": "Ambilight 3%",
    "Ambilight 6%": "Ambilight 6%",
    "Ambilight 9%": "Ambilight 9%",
    "Standard stream": "Стандартний потік",
    "Custom gamma": "Користувацька гама",
    "Standard gamma": "Стандартна гама",
    "Metrics": "Метрики",
    "Fast": "Швидко",
    "Smooth": "Плавний",
    "R": "R",
    "G": "G",
    "B": "B",
    "Qt": "Qt",
    "Save": "Зберегти",
    "Load": "Завантажити",
    "Load LUT ": "Завантажити LUT ",
    "Live settings": "Налаштування наживо",
    "Bri ": "Яскр. ",
    "Capture ": "Захват ",
    "LEDs ": "LED ",
    "Mode: ": "Режим: ",
    "Scale mode: ": "Режим масштабу: ",
    "Stream ": "Потік ",
    "nits scale: ": "шкала nits: ",
    "max ": "макс ",
    "min ": "мін ",
    "x ": "x ",
    "°C": "°C",
    "·  ": "·  ",
}

_lock = threading.RLock()
_current = DEFAULT_LANGUAGE
_listeners = []
# extra keys observed in the QML sources (registered at boot by the Qt
# bridge) so `bridge.L["..."]` never resolves to undefined
_extra_keys = set()


# ---------------------------------------------------------------- language
def get_language():
    return _current


def set_language(code, persist=True):
    """Switch the active language; notifies every listener (Tk tree rescan,
    Qt bridge languageChanged). Returns True when the language changed."""
    global _current
    if code not in SUPPORTED_LANGUAGES:
        return False
    with _lock:
        if code == _current:
            return False
        _current = code
        if persist:
            try:
                save_to_config()
            except Exception as e:
                print(f"[WARN] i18n: failed to persist language: {e}")
        listeners = list(_listeners)
    for cb in listeners:
        try:
            cb(code)
        except Exception as e:
            print(f"[WARN] i18n listener failed: {e}")
    return True


def add_listener(cb):
    with _lock:
        if cb not in _listeners:
            _listeners.append(cb)


# ----------------------------------------------------------------- strings
def t(text):
    """Translate an English source string into the active language."""
    if not isinstance(text, str) or not text:
        return text
    if _current == "en":
        return text
    return _UK.get(text, text)


def has_source(text):
    """True when `text` is a known English UI string (Tk tree scanner)."""
    return isinstance(text, str) and text in _UK


def register_keys(keys):
    """Remember extra display strings (QML literals) for ui_map()."""
    with _lock:
        _extra_keys.update(k for k in keys if isinstance(k, str) and k)


def ui_map():
    """Snapshot {english: localized} for the active language, covering the
    curated table plus every key registered from the QML sources. Used by
    the QtBridge `L` property: `bridge.L["Save"]`."""
    if _current == "en":
        with _lock:
            return {k: k for k in _UK.keys() | _extra_keys}
    with _lock:
        keys = _UK.keys() | _extra_keys
        return {k: _UK.get(k, k) for k in keys}


# ------------------------------------------------------------- persistence
def _config_file():
    try:
        from path_utils import resolve_config_path
        return resolve_config_path("ui_language.json")
    except Exception:
        return os.path.join(os.path.expanduser("~"), "spectr_ui_language.json")


def save_to_config():
    path = _config_file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"language": _current}, f, ensure_ascii=False)
    except OSError as e:
        print(f"[WARN] i18n: cannot save language: {e}")


def init_from_config():
    """Load the persisted language at boot (silently, no notifications)."""
    global _current
    try:
        path = _config_file()
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            code = str(data.get("language", DEFAULT_LANGUAGE))
            if code in SUPPORTED_LANGUAGES:
                _current = code
                print(f"[OK] UI language: {LANGUAGE_NAMES[code]}")
    except (OSError, ValueError) as e:
        print(f"[WARN] i18n: cannot load language: {e}")
    return _current

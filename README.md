# Séance Web

**Séance** — движок интерактивных текстовых историй с веб-интерфейсом. Вы пишете
ветвящийся сценарий на простом DSL, приложение проверяет его, рисует ASCII-граф
сюжета и даёт пройти историю в браузере. Всё состояние игры живёт на клиенте,
сервер остаётся stateless и не требует базы данных.

Демо: побег из особняка, аварийная космическая станция и минимальный сценарий,
показывающий все конструкции языка.

## Стек

- Python 3.11+
- FastAPI + uvicorn
- Jinja2-шаблоны
- чистый HTML/CSS/JS без сборщиков и фреймворков
- без БД и без серверных сессий

## Структура

```text
app/
  main.py              # FastAPI-приложение и все роуты
  dsl/                 # lexer, parser, AST, ошибки
  engine/              # runtime и состояние игры
  analysis/            # валидатор и ASCII-граф
  stories/             # три демо-истории
  templates/           # index.html, play.html, graph.html
  static/              # style.css, play.js
tests/                 # 54 теста: parser, runtime, validator, API
requirements.txt
render.yaml
Procfile
```

## Локальный запуск

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Откройте <http://127.0.0.1:8000>.

Приложение читает порт из `PORT`, поэтому в продакшене достаточно:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

## Деплой на Render

Репозиторий: <https://github.com/aleksgrigorin228-cyber/seance-web>

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/aleksgrigorin228-cyber/seance-web)

Репозиторий уже содержит `render.yaml` (Blueprint) и `Procfile`.

**Вариант 1 — Blueprint (рекомендуется)**

1. Запушьте репозиторий на GitHub.
2. Откройте <https://dashboard.render.com/blueprints> → **New Blueprint Instance**.
3. Выберите репозиторий `seance-web` — Render сам прочитает `render.yaml`.
4. Нажмите **Apply**. Через пару минут появится HTTPS-ссылка вида
   `https://seance-web.onrender.com`.

**Вариант 2 — вручную**

1. <https://dashboard.render.com/> → **New** → **Web Service**.
2. Подключите репозиторий.
3. Runtime: **Python**.
4. Build Command: `pip install -r requirements.txt`.
5. Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
6. Environment Variable: `PYTHON_VERSION = 3.11.9` (опционально, но фиксирует версию).
7. **Create Web Service**.

После деплоя Render выдаст URL `https://<имя-сервиса>.onrender.com` — его можно
открывать в браузере и отправлять кому угодно. На free-плане сервис засыпает
после простоя и просыпается при первом запросе.

## Синтаксис DSL

```text
@title Побег из особняка
@author Anonymous
@start intro

# комментарий: метаданные задаются до первого узла

=== intro
Вы стоите в тёмной прихожей.

> Открыть левую дверь -> left_room
> Открыть правую дверь -> right_room

=== left_room
Кладовая. На полке — фонарь.
set has_lantern = true
add item lantern

> Вернуться -> intro

=== right_room
Гостиная. На столе — запертый ящик.

if has_lantern:
    > Осветить ящик фонарём -> box_open
else:
    > Попробовать открыть в темноте -> darkness

=== darkness
Вы порезали палец.
end bad_ending

=== box_open
В ящике — дневник.
end good_ending
```

Правила:

| Конструкция | Значение |
| --- | --- |
| `@key value` | метаданные; обязателен `@start node_id` |
| `=== node_id` | начало узла, `node_id` из `[a-z0-9_]` |
| `> Текст -> node_id` | выбор и переход |
| `set var = value` | переменная: `true`, `false`, число или строка в кавычках |
| `add item name` | добавить предмет в инвентарь |
| `remove item name` | убрать предмет из инвентаря |
| `if var:` / `else:` | условный блок; тело **обязательно с отступом**, вложенность запрещена |
| `end ending_id` | концовка |
| `# ...` | комментарий |

Условие считается истинным, если переменная задана и не равна `false`/`0`/пустой
строке, **или** если предмет с таким именем лежит в инвентаре. Так работают оба
варианта: `set has_lantern = true` и `add item lantern` + `if lantern:`.

Ошибки парсера содержат файл и номер строки:

```text
❌ story:23 — ожидалось '-> node_id' после выбора '> Открыть дверь'
```

## HTTP API

| Метод | Путь | Тело | Ответ |
| --- | --- | --- | --- |
| GET | `/` | — | HTML-главная |
| GET | `/play/{name}` | — | HTML-игра |
| GET | `/graph/{name}` | — | HTML-граф |
| GET | `/api/stories` | — | список демо-историй |
| POST | `/api/validate` | `{source}` | `{ok, issues:[{level,line,message}]}` |
| POST | `/api/graph` | `{source}` | `{ascii}` |
| POST | `/api/play/start` | `{source}` | `{state, node, text, choices, ending, title}` |
| POST | `/api/play/step` | `{source, state, choice_index}` | то же, что `start` |

`choice_index` — индекс выбора с нуля, как в массиве `choices`. Состояние —
обычный JSON, клиент хранит его у себя и присылает обратно:

```json
{
  "variables": {"has_lantern": true},
  "inventory": ["lantern"],
  "current_node": "right_room"
}
```

Пример запроса:

```bash
curl -s -X POST http://127.0.0.1:8000/api/play/start \
  -H "Content-Type: application/json" \
  -d '{"source": "@start intro\n=== intro\nПривет.\n> Дальше -> end\n=== end\nend good_ending\n"}'
```

## ASCII-граф

`POST /api/graph` и страница `/graph/{name}` строят слоистый граф: BFS от
`@start`, прямоугольники по слоям, стрелки переходов, `↻` у узлов в цикле,
`⏹` у концовок, `┄┄▶` у обратных рёбер.

Граф `escape_mansion.story`:

```text
Слой 0:
┌─────────┐
│ intro ↻ │
└─────────┘
  intro ├──▶ left_room ↻ (слой 1)
        ├──▶ right_room ↻ (слой 1)
        └──▶ upstairs ↻ (слой 1)

Слой 1:
┌─────────────┐  ┌──────────────┐  ┌────────────┐
│ left_room ↻ │  │ right_room ↻ │  │ upstairs ↻ │
└─────────────┘  └──────────────┘  └────────────┘
  left_room └┄┄▶ intro ↻ (слой 0)
  right_room ├──▶ box_open ↻ (слой 2)
             ├──▶ darkness (слой 2)
             └┄┄▶ intro ↻ (слой 0)
  upstairs ├──▶ attic ↻ (слой 2)
           └──▶ master_bedroom ↻ (слой 2)

Слой 2:
┌─────────┐  ┌────────────┐  ┌────────────┐  ┌──────────────────┐
│ attic ↻ │  │ box_open ↻ │  │ darkness ⏹ │  │ master_bedroom ↻ │
└─────────┘  └────────────┘  └────────────┘  └──────────────────┘
  attic ├──▶ roof (слой 3)
        ├──▶ trunk ↻ (слой 3)
        └┄┄▶ upstairs ↻ (слой 1)
  box_open ├──▶ diary ↻ (слой 3)
           └┄┄▶ upstairs ↻ (слой 1)
  master_bedroom ├┄┄▶ intro ↻ (слой 0)
                 └──▶ safe ↻ (слой 3)

Слой 3:
┌─────────┐  ┌────────┐  ┌────────┐  ┌─────────┐
│ diary ↻ │  │ roof ⏹ │  │ safe ↻ │  │ trunk ↻ │
└─────────┘  └────────┘  └────────┘  └─────────┘
  diary └┄┄▶ upstairs ↻ (слой 1)
  safe ├┄┄▶ master_bedroom ↻ (слой 2)
       ├──▶ safe_locked ↻ (слой 4)
       └──▶ safe_open (слой 4)
  trunk └┄┄▶ attic ↻ (слой 2)

Слой 4:
┌───────────────┐  ┌─────────────┐
│ safe_locked ↻ │  │ safe_open ⏹ │
└───────────────┘  └─────────────┘
  safe_locked └┄┄▶ master_bedroom ↻ (слой 2)
```

## Как это работает

1. **Lexer** разбивает файл на токены с номерами строк и отступами.
2. **Parser** строит AST: `Story → Node → TextBlock / Choice / Action /
   Conditional / EndBlock`. Ошибки сразу указывают строку.
3. **Validator** проверяет битые ссылки, тупики, недостижимые узлы и концовки,
   циклы без выхода и условия, которые не могут стать истинными.
4. **Runtime** применяет `set`/`add`/`remove` при входе в узел, фильтрует
   выборы через `if`/`else` и отдаёт JSON-представление узла.
5. **Граф** — BFS-слои от `@start` и ASCII-отрисовка рамок и стрелок;
   не-DAG обрабатывается через поиск сильно связных компонент (Tarjan).
6. **Клиент** хранит `state` в памяти страницы, сохраняет и загружает его через
   `localStorage`. Сервер не знает, кто играет, и не хранит сессий.

## Тесты

```bash
pytest -v
```

54 теста: все конструкции DSL, ошибки с номерами строк, runtime-переходы,
условия, сериализация состояния, валидатор, граф и все HTTP-эндпоинты.
Демо-истории проходят `validate` без ошибок и предупреждений.

## Лицензия

MIT — см. [LICENSE](LICENSE).

# Лабораторна робота №6. Діаграми послідовності ключових сценаріїв

**Студент:** Грушевицький Денис, ІПЗ-23-4 · **Предметна область:** вебсистема моніторингу, агрегації та аналізу цін на споживчі товари OnniMart (див. [lab_1](../lab_1))

## 1. Мета

Показати, хто кому й у якому порядку надсилає повідомлення у трьох ключових сценаріях OnniMart, і перевірити ці взаємодії на узгодженість із діаграмою класів та діаграмою станів.

## 2. Вихідні дані

| Що використано | Звідки |
|---|---|
| Варіанти використання UC-13, UC-15, UC-16 | [Лаб. 1](../lab_1) |
| Класи й операції | [Лаб2_діаграма_класів.puml](../lab_2/Лаб2_діаграма_класів.puml), [Лаб2_керівні_класи.puml](../lab_2/Лаб2_керівні_класи.puml) |
| Компоненти й черги | [Лаб. 3](../lab_3) |
| Алгоритм збору | [Лаб4_діаграма_діяльності.puml](../lab_4/Лаб4_діаграма_діяльності.puml) |
| Стани картки `Listing` | [Лаб5_діаграма_станів.puml](../lab_5/Лаб5_діаграма_станів.puml) |

З цієї лаби назви в коді моделей пишуться латиницею. Лаби 2–5 здані українською, тому відповідність назв зведено в [glossary.md](../glossary.md): `Listing` там це `КарткаМережі`, а `delist()` це `знятиЗПоказу()`.

Сценарії обрано так, щоб вони не дублювали один одного. А показує роботу кількох процесів одночасно, Б містить цикл і розгалуження за оцінкою, В ініціює людина, а розгалуження залежить від стану об'єктів.

| Крок | А: сеанс збору | Б: пакет зіставлення | В: підтвердження кандидата |
|---|---|---|---|
| Ініціатор | Актор `Scheduler` | `IngestionService` після кінця сеансу | Актор `Moderator` |
| Завершення | Сеанс закрито, запущено пакет | Усі картки опрацьовано, індекс оновлюється | Картку зіставлено або показано причину відмови |
| Фрагменти | alt, par, loop, opt, ref | loop, alt | alt, loop, opt |
| Тимчасовий об'єкт | немає | `CatalogIndex` живе один пакет | немає |

## 3. Виконання

Кожна діаграма лежить окремим файлом `.puml`, а її код наведено у звіті блоком `plantuml`, тож GitLab малює її прямо тут. Зображень SVG не додаю, бо рекомендації курсу забороняють рисунки.

### 3.1. Сценарій А: сеанс збору даних

Файл: [lab06_scrape_session.puml](lab06_scrape_session.puml)

```plantuml
@startuml
title Сценарій А: сеанс збору даних однієї мережі (UC-13)
skinparam sequenceMessageAlign center

actor "Scheduler" as T
participant "StoreChain" as C
participant "ScrapeRun" as R
participant "Scraper" as S <<external>>
participant "ChainSite" as W <<external>>
queue "ScrapeResults" as Q
participant "IngestionService" as I
participant "Listing" as L

T -> C : startScrape(full)
activate C
C -> C : hasActiveRun()
activate C
deactivate C

alt run is already queued or running
  C --> T : null
else no active run
  create R
  C -> R : <<create>>(trigger)
  activate R
  R --> C : run
  deactivate R
  C ->> S : enqueueTask(runId, maxPages)
  activate S
  C --> T : run
  deactivate C
  S -> W : getRobots()
  activate W
  W --> S : rules
  deactivate W

  alt crawling is forbidden by robots.txt
    S ->> Q : pushEvent(runFailed)
    I -> Q : pop()
    activate I
    activate Q
    Q --> I : runFailed
    deactivate Q
    I -> R : finish(FAILED)
    activate R
    R --> I : done
    deactivate R
    deactivate I
  else crawling is allowed
    par collecting
      loop while pages remain
        S -> W : getPage(url)
        activate W
        W --> S : page
        deactivate W
        S -> S : parseItems(page)
        activate S
        deactivate S
        S ->> Q : pushItems(items)
      end
      S ->> Q : pushEvent(runFinished)
      deactivate S
    else storing
      loop until runFinished arrives
        I -> Q : pop()
        activate I
        activate Q
        Q --> I : message
        deactivate Q
        opt message is an item
          I -> I : normalize(item)
          activate I
          deactivate I
          I -> I : saveListing(item)
          activate I
          I -> L : recordPrice(snapshot)
          activate L
          L --> I : changed
          deactivate L
          deactivate I
        end
        deactivate I
      end
    end
    I -> I : handleRunEvent(runFinished)
    activate I
    I -> R : finish(SUCCESS)
    activate R
    R --> I : done
    deactivate R
    opt full crawl and at least 50 % of cards seen
      I -> I : delistMissing(run)
      activate I
      I -> L : delist()
      activate L
      L --> I : done
      deactivate L
      deactivate I
    end
    ref over I, L : Сценарій Б: пакет зіставлення (lab06_match_batch.puml)
    deactivate I
  end
end
@enduml
```

Планувальник викликає `startScrape`, а мережа самовикликом перевіряє, чи немає активного сеансу. Це той самий крок, який з'явився в доріжці планувальника після виправлення Лаб. 4. Завдання йде до збирача асинхронно, бо HTTP-процес не може чекати годинний обхід.

Фрагмент `par` тут виправданий: збирач кладе картки в чергу, а `IngestionService` одночасно їх забирає, спільного порядку в цих гілок немає. Гілки розділяє черга `ScrapeResults`, вона ж пояснює, чому виклики `pushItems` асинхронні. Відмову robots.txt винесено в `alt` перед `par`, тож паралельна частина не запускається і воркер не чекає події, яка не прийде. Пакет зіставлення винесено в `ref`, інакше діаграма перестала б читатись.

### 3.2. Сценарій Б: пакет зіставлення

Файл: [lab06_match_batch.puml](lab06_match_batch.puml)

```plantuml
@startuml
title Сценарій Б: пакет зіставлення карток із каталогом (UC-15)
skinparam sequenceMessageAlign center

participant "IngestionService" as I
participant "MatchingService" as M
participant "CatalogIndex" as X
participant "Listing" as L
participant "MatchCandidate" as K
participant "Product" as P
participant "Meilisearch" as S <<external>>

I ->> M : schedule()
activate M
M -> M : loadPending()
activate M
deactivate M

create X
M -> X : <<create>>()
activate X
X --> M : index
deactivate X

loop for each variant of the catalog
  M -> X : addVariant(variant)
  activate X
  X --> M : done
  deactivate X
end

loop for each pending listing, listings with barcodes first
  M -> X : decide(listing)
  activate X
  X --> M : decision
  deactivate X

  alt barcode match or (score >= 0.90 and margin >= 0.05)
    M -> L : link(variant, score)
    activate L
    L --> M : done
    deactivate L
  else otherwise, score >= 0.70
    M -> L : proposeCandidate(candidate)
    activate L
    create K
    L -> K : <<create>>(variant, score)
    activate K
    K --> L : candidate
    deactivate K
    L --> M : done
    deactivate L
  else score < 0.70
    M -> P : addVariant(variant)
    activate P
    P --> M : done
    deactivate P
    M -> L : link(variant, score)
    activate L
    L --> M : done
    deactivate L
  end
end

M -> X : <<destroy>>()
destroy X
M ->> S : reindex()
deactivate M
@enduml
```

`CatalogIndex` створюється на початку пакета й знищується в кінці. Це тимчасовий об'єкт у прямому сенсі: `MatchingService.execute()` будує його заново, щоб ручні рішення й вимкнені правила діяли вже з наступного пакета, тож зберігати його немає сенсу.

Цикл спершу бере картки зі штрихкодами, бо вони дають надійні якорі для решти. Три гілки `alt` збігаються з порогами 0,70 і 0,90 та відривом 0,05 із Лаб. 4 та Лаб. 5. `reindex()` асинхронний, збій пошуку не скасовує рішень пакета.

### 3.3. Сценарій В: модератор підтверджує кандидата

Файл: [lab06_moderation.puml](lab06_moderation.puml)

```plantuml
@startuml
title Сценарій В: модератор підтверджує кандидата (UC-16)
skinparam sequenceMessageAlign center

actor "Moderator" as U
participant "WebClient" as W
participant "ModerationService" as MS
participant "candidate : MatchCandidate" as K
participant "other : MatchCandidate" as O
participant "Listing" as L
participant "ProductVariant" as V
queue "MatchingRequests" as Q

U -> W : confirmPair(candidate)
activate W
W -> MS : acceptCandidate(id)
activate MS
MS -> K : isActual()
activate K
K --> MS : actual
deactivate K

alt candidate is decided or the listing is already linked
  MS --> W : ConflictError
  W --> U : showMessage("Кандидат уже неактуальний")
else candidate is actual
  MS -> L : foreignBarcodes(variant)
  activate L
  L --> MS : foreign
  deactivate L

  alt a barcode of the listing belongs to another variant
    MS --> W : ConflictError
    W --> U : showMessage("Штрихкод належить іншому товару")
  else no foreign barcodes
    MS -> K : accept()
    activate K
    K --> MS : done
    deactivate K
    MS -> L : acceptCandidate(candidate)
    activate L
    loop for each other SUGGESTED candidate
      L -> O : reject()
      activate O
      O --> L : done
      deactivate O
    end
    L --> MS : done
    deactivate L
    opt the listing has barcodes unknown to the catalog
      MS -> V : addBarcode(gtin)
      activate V
      V --> MS : barcode
      deactivate V
    end
    MS ->> Q : request()
    MS --> W : done
    W --> U : showResult()
  end
end
deactivate MS
deactivate W
@enduml
```

Перший `alt` розгалужує сценарій за станом об'єктів: кандидат міг застаріти, поки сторінка модератора була відкрита. Другий `alt` захищає каталог: якщо штрихкод картки вже належить іншому фасуванню, підтвердження суперечило б йому. Решту кандидатів картки відхиляє сама картка в циклі, а `opt` додає нові штрихкоди до фасування. Після рішення сервіс асинхронно просить новий пакет, модератор його не чекає.

### 3.4. Простежуваність до діаграми класів

Третя колонка містить назву з Лаб. 2. Позначка «додано» означає, що операцію внесено до діаграми класів під час цієї роботи.

| Повідомлення | Отримувач | Операція в Лаб. 2 | Висновок |
|---|---|---|---|
| `startScrape(full)` | `StoreChain` | `запуститиЗбір(повний)` | Є |
| `hasActiveRun()` | `StoreChain` | `маєАктивнийСеанс()` | Додано |
| `<<create>>(trigger)`, `finish(status)` | `ScrapeRun` | конструктор, `завершити(с)` | Є |
| `recordPrice(snapshot)` | `Listing` | `зафіксуватиЦіну(з)` | Є |
| `delist()` | `Listing` | `знятиЗПоказу()` | Додано за Лаб. 5 |
| `link(variant, score)` | `Listing` | `привʼязати(ф, оцінка)` | Є |
| `proposeCandidate(candidate)` | `Listing` | `запропонуватиКандидата(к)` | Додано за Лаб. 5 |
| `acceptCandidate(candidate)` | `Listing` | `прийнятиКандидата(к)` | Додано за Лаб. 5 |
| `foreignBarcodes(variant)` | `Listing` | `чужіШтрихкоди(ф)` | Додано |
| `<<create>>(variant, score)` | `MatchCandidate` | конструктор `КандидатЗіставлення` | Є |
| `accept()`, `reject()` | `MatchCandidate` | `прийняти()`, `відхилити()` | Є |
| `isActual()` | `MatchCandidate` | `чиАктуальний()` | Додано |
| `addVariant(variant)` | `Product` | `додатиФасування(ф)` | Є |
| `addBarcode(gtin)` | `ProductVariant` | `додатиШтрихкод(gtin)` | Є |
| `normalize`, `saveListing`, `handleRunEvent`, `delistMissing` | `IngestionService` | `нормалізувати`, `зберегтиКартку`, `обробитиПодію`, `знятиЗниклі` | Додано новий керівний клас |
| `schedule()`, `loadPending()` | `MatchingService` | `запланувати()`, `завантажитиНезіставлені()` | Додано новий керівний клас |
| `acceptCandidate(id)` | `ModerationService` | `прийнятиКандидата(id)` | Додано новий керівний клас |
| `addVariant(variant)`, `decide(listing)`, `<<create>>`, `<<destroy>>` | `CatalogIndex` | `додатиФасування(ф)`, `вирішити(к)` | Додано новий тимчасовий клас |
| `confirmPair(candidate)` | `WebClient` | `Модератор.підтвердитиПару(к)` | Операція актора, яку приймає компонент «Веб-клієнт» із Лаб. 3 |
| `showMessage`, `showResult` | `WebClient` | немає | Межа системи, реакція інтерфейсу, класом не моделюється |
| `enqueueTask`, `getRobots`, `getPage`, `parseItems` | `Scraper`, `ChainSite` | немає | Зовнішні учасники, інтерфейс `IScrapeTasks` із Лаб. 3 |
| `pushItems`, `pushEvent`, `pop`, `request` | `ScrapeResults`, `MatchingRequests` | немає | Черги, інтерфейси `IScrapeResults` та `IMatchingRequests` із Лаб. 3 |
| `reindex()` | `Meilisearch` | немає | Зовнішній учасник із Лаб. 3 |

Таблиця показала головну прогалину: у Лаб. 2 не було класу, який би керував сценаріями. Сервіси винесено на окрему діаграму, щоб модель предметної області не перетворилась на опис коду.

### 3.5. Звірка з діаграмою станів

Для об'єкта `Listing` реакції зі сценаріїв Б і В звірено з [діаграмою станів Лаб. 5](../lab_5/Лаб5_діаграма_станів.puml).

| Повідомлення | Перехід у Лаб. 5 | Висновок |
|---|---|---|
| `link()`, штрихкод або оцінка ≥ 0,90 з відривом ≥ 0,05 | Очікує → Зіставлена автоматично | Узгоджено |
| `link()`, оцінка < 0,70 | Очікує → Зіставлена автоматично | Узгоджено |
| `proposeCandidate()` | Очікує → На модерації | Узгоджено |
| `acceptCandidate()` | На модерації → Підтверджена | **Р1:** на діаграмі немає умови про чужі штрихкоди |
| `reject()` для решти кандидатів | Спершу `exit / закритиКандидатів()`, тепер дія переходу T6 | Узгоджено |
| `recordPrice()` | Внутрішній перехід «Актуальна» або Знята → H | Узгоджено |
| `delist()` зі стану «На модерації» | Актуальна → Знята, спрацьовує `exit` | **Р2:** у коді кандидати не закриваються |
| `acceptCandidate()` для знятої картки | Переходу немає | **Р3:** у коді це можливо |
| `link()` для знятої картки | Переходу немає | **Р4:** у коді це можливо |

| № | Що знайдено | План усунення |
|---|---|---|
| Р1 | `acceptCandidate` відмовляє, якщо штрихкод картки належить іншому фасуванню, а перехід у Лаб. 5 не має такої умови | Додати охоронну умову `[штрихкоди картки не чужі]`. **Усунено** в Лаб. 5 |
| Р2 | `delistMissing()` не чіпає кандидатів, вони лишаються `SUGGESTED`. За діаграмою вихід зі стану мав би їх закрити, а H знову створив би через `entry` | Закривати кандидатів на переходах `прийнятиКандидата` і `відхилитиКандидатів`, а не в `exit`: зникнення картки із сайту не є відмовою модератора. **Усунено** в Лаб. 5 |
| Р3 | Черга модерації не фільтрує `delistedAt`, тож модератор бачить і може підтвердити зняту картку | Показувати в черзі лише актуальні картки |
| Р4 | Пакет бере незіставлені картки без перевірки `delistedAt` | Додати перевірку в запит: на діаграмі такого переходу немає, зняту картку спершу мають побачити знову |

Модель і прототип тут розходяться в обидва боки. Р1 це недоробка діаграми, Р3 недоробка коду, а Р2 показує, що `exit` у Лаб. 5 узагальнив більше, ніж варто було. Код прототипу в цій роботі не змінювався. Р1 і Р2 згодом усунено в самій діаграмі станів, після того як Лаб. 7 і Лаб. 8 підтвердили їх формально. Р3 і Р4 стосуються коду й лишаються задачами для нього.

### 3.6. Відповідність вимогам завдання

| Вимога | Де виконано |
|---|---|
| Три лінії життя, актор або зовнішній учасник | А: 8, актор `Scheduler`; Б: 7, зовнішній `Meilisearch`; В: 8, актор `Moderator` |
| Синхронні, асинхронні, повернення | А: `enqueueTask` асинхронне, `getPage` із поверненням; Б: `reindex` асинхронне; В: `request` асинхронне |
| Самовиклик | А: `hasActiveRun`, `normalize`; Б: `loadPending` |
| Створення та знищення | Б: `CatalogIndex`; також створення `ScrapeRun` і `MatchCandidate` |
| alt, opt, loop, par | А: усі чотири; Б: loop, alt; В: alt, opt, loop |
| ref | А: посилання на сценарій Б |
| Активації | На всіх об'єктах, що виконують роботу |

## 4. Узгодженість з попередніми лабами

**Зауваження викладача.** Під час цієї роботи виправлено всі зауваження до попередніх лаб.

| Лаба | Зауваження | Що зроблено |
|---|---|---|
| 2 | Множинність на шести зв'язках | На рефлексивній агрегації `Категорія` проставлено `0..1` і `0..*`. Решта п'ять це три узагальнення й дві реалізації, вони пов'язують класи, а не екземпляри, тож множинності в UML не мають. Це пояснено у звіті |
| 2 | Діаграма не має дублювати схему БД | Технічних таблиць на діаграмі немає. Прибрано службові поля `id`, `ключДедуплікації`, `деталі`. Керівні класи винесено на окрему діаграму |
| 3 | Висновок повторює мету | До висновку додано відповідь: стороннім особам архітектуру найкраще пояснює діаграма компонентів |
| 3 | Лінії drawio не прикріплені | Усі лінії діаграми компонентів прив'язано до елементів, вони рухаються разом із ними. На двох інших діаграмах лінії вже були прив'язані |
| 4 | Об'єкти показано примітками | У `.puml` примітки замінено окремими об'єктними вузлами, у drawio такі вузли вже були |
| 4 | Мало дій у доріжці «Планувальник» | Додано читання розкладу, пошук активного сеансу, рішення й пропуск мережі. Це реальні кроки `ScrapeScheduler.tick()` і `triggerScrape()` |
| 5 | Куди повертає H одразу після створення | H повертає в «Очікує зіставлення»: картка входить у стан через початковий псевдостан, тому підстан уже запам'ятано. На діаграмі додано перехід за замовчуванням, у звіті додано послідовність В |
| 5 | Методи, яких бракує в класі | Методи внесено до Лаб. 2, таблицю 5 звіту оновлено. Подію `зниклаЗОбходу()` перейменовано на `знятиЗПоказу()`, щоб вона збігалась із методом |

**Вихідні файли.** На git додано джерела всіх діаграм: `.puml` для лаб 1, 2, 3 і оновлені `.puml` лаб 4, 5. Оригінального `.drawio` діаграми варіантів використання Лаб. 1 немає, тому її джерелом є `.puml`, відтворений із рисунка звіту. Звіт Лаб. 1 тоді не змінювався, його оновлено пізніше, коли Лаб. 8 показала, що адміністратор має бути спеціалізацією модератора.

**Зміни моделі через цю лабу.**

| Елемент | Де вже є | Що змінилося |
|---|---|---|
| `StoreChain.hasActiveRun()` | Лаб. 2, клас `ТорговельнаМережа` | Додано операцію |
| `Listing.foreignBarcodes()` | Лаб. 2, клас `КарткаМережі` | Додано операцію |
| `MatchCandidate.isActual()` | Лаб. 2, клас `КандидатЗіставлення` | Додано операцію |
| `IngestionService`, `MatchingService`, `ModerationService`, `CatalogIndex` | Лаб. 2 | Нова діаграма керівних класів |
| Назви латиницею | `glossary.md` | Новий словник моделі |

## 5. Використання ШІ

Просив Claude Code скласти чернетки діаграм за текстом сценаріїв і кодом сервісів `ScraperService`, `IngestionService`, `MatchingService`, `ModerationService`.

Модель запропонувала робочу послідовність, але дещо довелося змінити.

| Що було в чернетці | Що зроблено і чому |
|---|---|
| `par` для оновлення статистики й пошукового індексу в сценарії Б | Прибрано. У коді це послідовні виклики, тож `par` приховав би залежність. `par` лишився там, де паралельність справжня, між збирачем і воркером |
| Відхилення решти кандидатів як окремий метод картки | Замінено циклом з `reject()`: така операція вже є в Лаб. 2, новий метод не потрібен |
| Самовиклик для підрахунку пропущених карток у сценарії Б | Прибрано: це внутрішня статистика пакета, а не операція моделі |

Звірку зі станами перевіряв за кодом: розбіжності Р2–Р4 підтверджено запитами в `moderation.service.ts`, `catalog.service.ts` та `matching.service.ts`.

## 6. Висновки

Діаграми послідовності виявили те, чого не показала жодна попередня модель. У Лаб. 2 не було керівних класів, тому чотири сервісні об'єкти довелось додати окремою діаграмою, а три операції внести до наявних класів.

Звірка з діаграмою станів дала чотири розбіжності. Головна з них стосується дії `exit` стану «На модерації»: вона спрацьовує і при знятті картки з показу, хоча зникнення товару із сайту не означає відмову модератора. Отже, закривати кандидатів треба на самих переходах. Дві інші розбіжності показують прогалини вже в коді: зняту картку можна підтвердити й зіставити, хоча діаграма цього не передбачає.

`par` виправданий лише між збирачем і воркером, бо їх розділяє черга. У сценарії пакета паралельності немає, хоч вона й напрошувалась, тому від цього фрагмента там відмовився. Тимчасовим об'єктом виявився `CatalogIndex`, а не окремий запис у БД, бо його навмисно будують заново для кожного пакета.

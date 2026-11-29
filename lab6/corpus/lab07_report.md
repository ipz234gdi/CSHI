# Лабораторна робота №7. Формальна специфікація зіставлення карток

**Студент:** Грушевицький Денис, ІПЗ-23-4 · **Предметна область:** вебсистема моніторингу, агрегації та аналізу цін на споживчі товари OnniMart (див. [lab_1](../lab_1))

## 1. Мета

Формально описати найкритичніший фрагмент OnniMart у нотації Z та мовою VDM-SL, перевірити його обов'язками доведення і зафіксувати, які неоднозначності вимог та розбіжності з UML-моделями виявила формалізація.

## 2. Вихідні дані

Обрано зіставлення карток мереж із каталогом. Помилка тут дорога: неправильна прив'язка показує покупцеві ціну чужого товару, а перезаписане рішення модератора губить ручну роботу.

| Що використано | Звідки |
|---|---|
| Класи `Listing`, `ProductVariant`, `Barcode`, `MatchCandidate` | [Лаб. 2](../lab_2/Лаб2_діаграма_класів.puml), назви в [glossary.md](../glossary.md) |
| Стани `Listing` | [Лаб. 5](../lab_5/Лаб5_діаграма_станів.puml) |
| Сценарії Б і В | [Лаб. 6](../lab06/lab06_report.md) |

### Бізнес-правила

| № | Правило | Джерело |
|---|---|---|
| П1 | Картка зіставлена не більше ніж з одним фасуванням | Асоціація `Listing "0..*" -- "0..1" ProductVariant` (Лаб. 2) |
| П2 | Штрихкод належить одному фасуванню | `Barcode.gtin` є ключем таблиці, композиція `ProductVariant *-- Barcode` |
| П3 | Картка має фасування тоді й лише тоді, коли зіставлена автоматично або підтверджена | Підстани «Актуальної» (Лаб. 5) |
| П4 | Картка на модерації тоді й лише тоді, коли має кандидатів | Дія `створитиКандидатів()` переходу до «На модерації» (Лаб. 5) |
| П5 | Оцінка кандидата не менша за 0,70. Автоматично картку зіставляють лише за штрихкодом або за оцінкою ≥ 0,90 з відривом ≥ 0,05 від другого кандидата | Охоронні умови T2 і T4 (Лаб. 5), `catalog-index.ts` |
| П6 | Відхилену пару більше не пропонують | Коментар до `CandidateStatus.REJECTED` у схемі БД |
| П7 | Підтверджена картка не суперечить штрихкодам: усі її коди належать її фасуванню | Другий `alt` сценарію В (Лаб. 6) |
| П8 | Картку знімають лише після повного обходу, у якому побачено не менше 50 % карток | Охоронна умова (Лаб. 5), `MIN_SEEN_SHARE_TO_DELIST` |
| П9 | Модерація картки, знятої з показу понад 30 днів, закривається, її кандидати прострочені, а не відхилені | Аналіз живучості (Лаб. 8), внутрішній перехід стану «Знята з показу» (Лаб. 5) |

П5, П8 і П9 містять числові межі, а П1, П3 і П7 зв'язують дві сутності.

### Неоднозначності, виявлені під час формалізації

| № | Що було неоднозначним | Рішення |
|---|---|---|
| Н1 | Оцінка `double` від 0 до 1: Z і VDM-SL зручніше працюють із цілими, а межі 0,70 і 0,90 треба порівнювати точно | Оцінка у відсотках, ціле від 0 до 100, пороги 70 і 90, відрив 5 |
| Н2 | Що відбувається з кандидатами, коли картку зняли з показу? Діаграма станів каже одне, код інше (Р2 із Лаб. 6) | Кандидати зберігаються. Зникнення товару із сайту не є рішенням модератора, а `Relist` повертає картку разом із ними |
| Н3 | Чи можна підтвердити або зіставити зняту картку? Ні діаграма, ні текст вимог не забороняють цього словами | Заборонено передумовою `l? ∉ delisted`, це відповідає відсутнім переходам Лаб. 5 |
| Н4 | Чи вважати відв'язану пару відхиленою? `Unlink` не проходить через модератора як кандидат | Так: пара потрапляє до `rejected`, інакше наступний пакет зіставить картку так само помилково. Код робить те саме через `details.reason = 'unlinked'` |

## 3. Виконання

### 3.1. Z-специфікація

Повний файл: [lab07_matching_z.txt](lab07_matching_z.txt). Нижче наведено основні схеми. Схеми `AddListing`, `AutoLink`, `LinkNewVariant`, `RejectCandidates`, `Unlink`, `Delist`, `Relist` будуються так само й лежать у файлі.

**Типи й константи.** `MATCHSTATUS` повторює чотири підстани складеного стану «Актуальна». Стан «Знята з показу» задано окремою множиною `delisted`, бо він ортогональний до них: картка лишається підтвердженою, навіть коли її знято. Саме це робить псевдостан H у Лаб. 5.

```text
[LISTING, VARIANT, GTIN]

MATCHSTATUS ::= pending | autoMatched | inReview | confirmed

matched == {autoMatched, confirmed}

│ reviewMin, autoMin, minMargin, minSeenPercent, expiryDays : ℕ
├──────────────────
│ reviewMin = 70
│ autoMin = 90
│ minMargin = 5
│ minSeenPercent = 50
│ expiryDays = 30
```

**Схема стану.**

```text
┌─ Matching ───────────────────────────────────────────────────────────
│ status    : LISTING ⇸ MATCHSTATUS
│ variantOf : LISTING ⇸ VARIANT
│ suggested : LISTING × VARIANT ⇸ reviewMin .. 100
│ rejected  : LISTING ↔ VARIANT
│ delisted  : ℙ LISTING
│ owner     : GTIN ⇸ VARIANT
│ codes     : LISTING ⇸ ℙ GTIN
├──────────────────────────────────────────────────────────────────────
│ dom variantOf = { l : dom status | status l ∈ matched }
│ { p : dom suggested • first p } = { l : dom status | status l = inReview }
│ dom suggested ∩ rejected = ∅
│ delisted ⊆ dom status
│ dom codes = dom status
│ ∀ l : dom status | status l = confirmed •
│     codes l ⊆ dom owner ∧ owner ⦇ codes l ⦈ ⊆ {variantOf l}
└──────────────────────────────────────────────────────────────────────
```

**Що виражено структурою, а не предикатом:** П1 тим, що `variantOf` є функцією, П2 тим, що `owner` є функцією, нижня межа П5 типом значень `suggested`. Верхньої межі 89 у типі немає: кандидат з оцінкою 95 можливий, коли другий кандидат має 92 і відрив замалий для автоматики. Рядки інваріанта відповідають правилам П3, П4, П6, далі дві умови цілісності, останній рядок це П7. Він же найсильніший, бо пов'язує картку, фасування й штрихкод.

Спочатку останній рядок вимагав лише `owner g = variantOf l` для кодів, які вже мають власника. Під час доведення для `AcceptCandidate` стало видно, що цього мало: новий код однієї картки міг би стати чужим для іншої, раніше підтвердженої. Тому додано умову `codes l ⊆ dom owner`.

**Операція: запропонувати кандидатів** (перехід `запропонуватиКандидата`, сценарій Б).

```text
┌─ ProposeCandidates ────────────────────────────────────
│ ΔMatching
│ l? : LISTING
│ offers? : VARIANT ⇸ reviewMin .. 100
├────────────────────────────────────────────────────────
│ l? ∈ dom status
│ status l? = pending
│ l? ∉ delisted
│ offers? ≠ ∅
│ ∀ v : dom offers? • (l? ↦ v) ∉ rejected
│ status' = status ⊕ {l? ↦ inReview}
│ suggested' = suggested ∪ { v : dom offers? • (l?, v) ↦ offers? v }
│ variantOf' = variantOf ∧ rejected' = rejected
│ delisted' = delisted ∧ owner' = owner ∧ codes' = codes
└────────────────────────────────────────────────────────
```

**Операція: прийняти кандидата** (перехід `прийнятиКандидата`, сценарій В).

```text
┌─ AcceptCandidate ──────────────────────────────────────
│ ΔMatching
│ l? : LISTING
│ v? : VARIANT
├────────────────────────────────────────────────────────
│ (l?, v?) ∈ dom suggested
│ l? ∉ delisted
│ ∀ g : codes l? ∩ dom owner • owner g = v?
│ status' = status ⊕ {l? ↦ confirmed}
│ variantOf' = variantOf ∪ {l? ↦ v?}
│ suggested' = { p : dom suggested | first p = l? } ⩤ suggested
│ rejected' = rejected ∪ { p : dom suggested | first p = l? ∧ second p ≠ v? }
│ owner' = owner ∪ ((codes l? ∖ dom owner) × {v?})
│ delisted' = delisted ∧ codes' = codes
└────────────────────────────────────────────────────────
```

**Операція: закрити прострочену модерацію** (внутрішній перехід `минуло30Днів()` стану «Знята з показу», правило П9).

```text
┌─ ExpireReview ─────────────────────────────────────────
│ ΔMatching
│ l? : LISTING
│ days? : ℕ
├────────────────────────────────────────────────────────
│ l? ∈ delisted
│ status l? = inReview
│ days? > expiryDays
│ status' = status ⊕ {l? ↦ pending}
│ suggested' = { p : dom suggested | first p = l? } ⩤ suggested
│ variantOf' = variantOf ∧ rejected' = rejected
│ delisted' = delisted ∧ owner' = owner ∧ codes' = codes
└────────────────────────────────────────────────────────
```

Пари не потрапляють до `rejected`, тож після повернення картки їх можна запропонувати знову. Картка лишається знятою, а статус `pending` означає, що H поверне її в «Очікує зіставлення».

**Запит: черга модерації.**

```text
┌─ ReviewQueue ──────────────────────────────────────────
│ ΞMatching
│ queue! : ℙ LISTING
├────────────────────────────────────────────────────────
│ queue! = { l : dom status | status l = inReview ∧ l ∉ delisted }
└────────────────────────────────────────────────────────
```

**Повна операція.** Помилкові ситуації відповідають відмовам `ConflictError` у сценарії В. Схема `ListingDelisted` додана специфікацією, у коді такої перевірки немає.

```text
REPORT ::= ok | staleCandidate | listingDelisted | foreignBarcode

Success ≙ [ r! : REPORT | r! = ok ]

AcceptCandidateTotal ≙ (AcceptCandidate ∧ Success) ∨ StaleCandidate ∨ ListingDelisted ∨ ForeignBarcode
```

Умови трьох помилкових схем разом із передумовою `AcceptCandidate` покривають усі випадки, тож повна операція визначена для будь-яких входів, а в помилкових гілках стан не змінюється завдяки `Ξ`.

### 3.2. VDM-SL специфікація

Файл: [lab07_matching.vdmsl](lab07_matching.vdmsl)

```vdm
-- Лабораторна робота №7. VDM-SL: зіставлення карток мереж із каталогом (OnniMart)

values
  REVIEW_MIN : nat = 70;
  AUTO_MIN : nat = 90;
  MIN_MARGIN : nat = 5;
  MIN_SEEN_PERCENT : nat = 50;
  EXPIRY_DAYS : nat = 30;
  MATCHED : set of MatchStatus = {<AutoMatched>, <Confirmed>}

types
  ListingId = token;
  VariantId = token;
  Gtin = token;

  MatchStatus = <Pending> | <AutoMatched> | <InReview> | <Confirmed>;

  ReviewScore = nat
  inv s == REVIEW_MIN <= s and s <= 100;

  Pair :: listing : ListingId
          variant : VariantId

state Matching of
  status    : map ListingId to MatchStatus
  variantOf : map ListingId to VariantId
  suggested : map Pair to ReviewScore
  rejected  : set of Pair
  delisted  : set of ListingId
  owner     : map Gtin to VariantId
  codes     : map ListingId to set of Gtin
inv mk_Matching(stat, vo, su, re, de, ow, co) ==
  dom vo = {l | l in set dom stat & stat(l) in set MATCHED}
  and {p.listing | p in set dom su} = {l | l in set dom stat & stat(l) = <InReview>}
  and dom su inter re = {}
  and de subset dom stat
  and dom co = dom stat
  and (forall l in set dom stat &
         stat(l) = <Confirmed> =>
           (co(l) subset dom ow and forall g in set co(l) & ow(g) = vo(l)))
init s == s = mk_Matching({|->}, {|->}, {|->}, {}, {}, {|->}, {|->})
end

functions
  -- явна функція: черга модерації (відповідає запиту ReviewQueue)
  reviewQueue : map ListingId to MatchStatus * set of ListingId -> set of ListingId
  reviewQueue(stat, de) ==
    {l | l in set dom stat & stat(l) = <InReview> and l not in set de};

  -- усі пари кандидатів однієї картки
  pairsOf : ListingId * map Pair to ReviewScore -> set of Pair
  pairsOf(l, su) ==
    {p | p in set dom su & p.listing = l};

  -- нові штрихкоди картки переходять до фасування, чужих не перезаписує
  extendOwner : map Gtin to VariantId * set of Gtin * VariantId -> map Gtin to VariantId
  extendOwner(ow, gs, v) ==
    ow munion {g |-> v | g in set gs \ dom ow};

  -- неявна функція: кандидат із найвищою оцінкою для картки
  bestCandidate(l : ListingId, su : map Pair to ReviewScore) v : VariantId
  pre exists p in set dom su & p.listing = l
  post exists p in set dom su &
         p.listing = l and p.variant = v
         and forall q in set dom su & q.listing = l => su(q) <= su(p)

operations
  AddListing : ListingId * set of Gtin ==> ()
  AddListing(l, gs) ==
    atomic (status := status munion {l |-> <Pending>};
            codes := codes munion {l |-> gs})
  pre l not in set dom status
  post status = status~ munion {l |-> <Pending>}
       and codes = codes~ munion {l |-> gs};

  AutoLink : ListingId * VariantId * nat * nat ==> ()
  AutoLink(l, v, s, m) ==
    atomic (status := status ++ {l |-> <AutoMatched>};
            variantOf := variantOf munion {l |-> v};
            owner := extendOwner(owner, codes(l), v))
  pre l in set dom status and status(l) = <Pending>
      and l not in set delisted
      and mk_Pair(l, v) not in set rejected
      and ((s >= AUTO_MIN and m >= MIN_MARGIN) or rng (codes(l) <: owner) = {v})
  post status = status~ ++ {l |-> <AutoMatched>}
       and variantOf = variantOf~ munion {l |-> v}
       and owner = extendOwner(owner~, codes(l), v);

  LinkNewVariant : ListingId * VariantId * nat ==> ()
  LinkNewVariant(l, v, s) ==
    atomic (status := status ++ {l |-> <AutoMatched>};
            variantOf := variantOf munion {l |-> v};
            owner := extendOwner(owner, codes(l), v))
  pre l in set dom status and status(l) = <Pending>
      and l not in set delisted
      and s < REVIEW_MIN
      and v not in set rng variantOf union rng owner
            union {p.variant | p in set dom suggested union rejected}
  post status = status~ ++ {l |-> <AutoMatched>}
       and variantOf = variantOf~ munion {l |-> v}
       and owner = extendOwner(owner~, codes(l), v);

  ProposeCandidates : ListingId * map VariantId to ReviewScore ==> ()
  ProposeCandidates(l, offers) ==
    atomic (status := status ++ {l |-> <InReview>};
            suggested := suggested munion
              {mk_Pair(l, v) |-> offers(v) | v in set dom offers})
  pre l in set dom status and status(l) = <Pending>
      and l not in set delisted
      and offers <> {|->}
      and forall v in set dom offers & mk_Pair(l, v) not in set rejected
  post status = status~ ++ {l |-> <InReview>}
       and suggested = suggested~ munion
             {mk_Pair(l, v) |-> offers(v) | v in set dom offers};

  AcceptCandidate : ListingId * VariantId ==> ()
  AcceptCandidate(l, v) ==
    let mine = pairsOf(l, suggested) in
      atomic (status := status ++ {l |-> <Confirmed>};
              variantOf := variantOf munion {l |-> v};
              suggested := mine <-: suggested;
              rejected := rejected union (mine \ {mk_Pair(l, v)});
              owner := extendOwner(owner, codes(l), v))
  pre mk_Pair(l, v) in set dom suggested
      and l not in set delisted
      and forall g in set codes(l) inter dom owner & owner(g) = v
  post status = status~ ++ {l |-> <Confirmed>}
       and variantOf = variantOf~ munion {l |-> v}
       and suggested = pairsOf(l, suggested~) <-: suggested~
       and rejected = rejected~ union (pairsOf(l, suggested~) \ {mk_Pair(l, v)})
       and owner = extendOwner(owner~, codes(l), v);

  Unlink : ListingId ==> ()
  Unlink(l) ==
    let v = variantOf(l) in
      atomic (status := status ++ {l |-> <Pending>};
              rejected := rejected union {mk_Pair(l, v)};
              variantOf := {l} <-: variantOf)
  pre l in set dom variantOf
  post status = status~ ++ {l |-> <Pending>}
       and rejected = rejected~ union {mk_Pair(l, variantOf~(l))}
       and variantOf = {l} <-: variantOf~;

  Delist : ListingId * bool * nat * nat ==> ()
  Delist(l, fullCrawl, seen, active) ==
    delisted := delisted union {l}
  pre l in set dom status and l not in set delisted
      and fullCrawl
      and seen * 100 >= active * MIN_SEEN_PERCENT
  post delisted = delisted~ union {l};

  -- правило з Лаб. 8: кандидати знятої понад 30 днів картки прострочені, а не відхилені
  ExpireReview : ListingId * nat ==> ()
  ExpireReview(l, days) ==
    atomic (status := status ++ {l |-> <Pending>};
            suggested := pairsOf(l, suggested) <-: suggested)
  pre l in set delisted and status(l) = <InReview>
      and days > EXPIRY_DAYS
  post status = status~ ++ {l |-> <Pending>}
       and suggested = pairsOf(l, suggested~) <-: suggested~
```

`ReviewScore` це тип з інваріантом, `reviewQueue` явна функція, що дослівно повторює запит Z, а `bestCandidate` неявна: вона не каже, як шукати максимум, і дозволяє будь-якого з кількох кандидатів з однаковою оцінкою. `AcceptCandidate` виконує присвоєння в `atomic`, бо перше з них окремо порушило б інваріант. Ідентифікатори латиницею, тому питання з апострофом U+02BC тут не виникає.

Специфікацію перевірено у VDMJ 4.7.0, це інструмент, на якому побудовано Overture. Розбір і перевірка типів пройшли без помилок, інструмент згенерував 62 обов'язки доведення. Їх він лише перелічує й не доводить, тому повне доведення виконано вручну в розділі 3.3 для основних операцій. Перша перевірка знайшла помилку: `st` є зарезервованим словом VDM-SL, тому змінну перейменовано на `stat`.

Сценарії виконання лежать у файлі [lab07_matching_test.vdmsl](lab07_matching_test.vdmsl). Під час запуску VDMJ перевіряє передумови, постумови, інваріант стану й інваріанти типів.

| Сценарій | Що перевіряє | Результат |
|---|---|---|
| `Happy()` | Створення, пропозиція, підтвердження, зняття, відв'язування, нова пропозиція | Виконано без порушень. Черга містить `l1`, бо `l2` знято, відхилених пар 2, власників штрихкодів 1 |
| `Foreign()` | Підтвердження зі штрихкодом іншого фасування | Відмова передумови `AcceptCandidate` (П7) |
| `DelistedAccept()` | Підтвердження знятої картки | Відмова передумови `AcceptCandidate` (Н3) |
| `RejectedAgain()` | Повторна пропозиція відхиленої пари | Відмова передумови `ProposeCandidates` (П6) |
| `BadScore()` | Кандидат з оцінкою 65 | Порушення інваріанта типу `ReviewScore` (П5) |
| `LowSeen()` | Зняття, коли побачено 40 % карток | Відмова передумови `Delist` (П8) |
| `PartialCrawl()` | Зняття після неповного обходу | Відмова передумови `Delist` (П8) |
| `AutoAndNew()` | Автоматичне зіставлення за оцінкою і за штрихкодом, нове фасування | Виконано, зіставлено 3 картки, власників штрихкодів 3 |
| `CloseScores()` | Кандидати з оцінками 95 і 91 | Виконано, обидва на модерації (П5) |
| `CloseAuto()` | Автоматика при оцінці 95 і відриві 4 | Відмова передумови `AutoLink` (П5), той самий випадок, що TC-16 Лаб. 10 |
| `UsedVariant()` | Нове фасування, яке вже має картку | Відмова передумови `LinkNewVariant` |
| `Expire()` | Зняття на модерації, минуло 31 день | Виконано: статус `<Pending>`, кандидатів 0, відхилених 0 (П9) |
| `ExpireEarly()` | Те саме, минуло рівно 30 днів | Відмова передумови `ExpireReview` (П9) |

Z-специфікацію інструментом не перевіряв, вона звірена вручну й узгоджена з VDM-SL.

### 3.3. Обов'язки доведення

**ОД1. Початковий стан задовольняє інваріант.** Усі змінні порожні. Обидві множини в першому рядку порожні, у другому теж. Перетин, включення й рівність доменів виконуються на порожніх множинах, квантор пробігає порожню множину й тому істинний.

**ОД2. `ProposeCandidates` зберігає інваріант.** Змінюються лише `status l?` і `suggested`.

- Рядок 1: `pending` і `inReview` не входять до `matched`, тож множина зіставлених карток не змінилась, `variantOf` теж.
- Рядок 2: `l?` з'являється в обох множинах одночасно, бо `offers? ≠ ∅`. До операції картка `l?` не мала пар, інакше за рядком 2 вона була б `inReview`, тому `∪` не створює конфлікту значень.
- Рядок 3: нові пари не входять до `rejected` за передумовою.
- Рядок 6: `status l?` не був `confirmed` і не став ним, решта карток не змінилась.

**ОД3. `AcceptCandidate` зберігає інваріант.**

- Рядок 1: `l?` стає `confirmed` і одночасно потрапляє до `dom variantOf'`. До операції `l? ∉ dom variantOf`, бо з рядка 2 вона була `inReview`, тож `∪` дає функцію.
- Рядок 2: усі пари `l?` вилучено, а статус перестав бути `inReview`.
- Рядок 3: `suggested'` не містить пар `l?`, а нові елементи `rejected'` це лише пари `l?`.
- Рядок 6 для `l?`: коди з власником належать `v?` за передумовою, решта отримує `v?` в `owner'`, отже `codes l? ⊆ dom owner'`.
- Рядок 6 для іншої підтвердженої картки `m`: її коди вже лежать у `dom owner`, а `owner'` додає лише ключі поза `dom owner`, тому значення для `m` не змінились. Без умови `codes l ⊆ dom owner` це міркування не проходить.

**ОД5. `ExpireReview` зберігає інваріант.** Змінюються лише `status l?` і пари `l?` у `suggested`.

- Рядок 1: `inReview` і `pending` не входять до `matched`, `variantOf` не змінюється.
- Рядок 2: усі пари `l?` вилучено, і статус перестав бути `inReview`, тож обидві множини втрачають `l?` разом.
- Рядки 3–5: `suggested` лише зменшується, `delisted` і `codes` не змінюються.
- Рядок 6: `l?` не був `confirmed` і не став ним.

**ОД4. Передумова `AcceptCandidate`.**

| Умова | Що буде без неї |
|---|---|
| `(l?, v?) ∈ dom suggested` | `status l?` може бути будь-яким, `variantOf` отримає другий рядок для вже зіставленої картки й перестане бути функцією (П1) |
| `l? ∉ delisted` | Інваріант не порушиться, але зламається правило Лаб. 5: зі стану «Знята з показу» такого переходу немає. Це бізнесова умова, а не структурна |
| `∀ g : codes l? ∩ dom owner • owner g = v?` | Порушиться рядок 6 (П7): підтверджена картка матиме код чужого фасування |

### 3.4. Простежуваність

| Правило | Z | VDM-SL | Елемент UML |
|---|---|---|---|
| П1 | Тип `variantOf` | `map ListingId to VariantId` | Множинність `0..1` біля `Фасування` (Лаб. 2) |
| П2 | Тип `owner` | `map Gtin to VariantId` | Композиція `Фасування *-- Штрихкод` (Лаб. 2) |
| П3 | Інваріант, рядок 1 | `inv`, рядок 1 | Підстани «Актуальної» (Лаб. 5) |
| П4 | Інваріант, рядок 2 | `inv`, рядок 2 | Дія `створитиКандидатів()` переходу T4 (Лаб. 5) |
| П5 | Тип значень `suggested`; передумова `AutoLink` | Тип `ReviewScore`; `pre` операції `AutoLink` | Умови T2 і T4 (Лаб. 5) |
| П6 | Інваріант, рядок 3; передумова `ProposeCandidates` | `inv`, рядок 3; `pre` | Перехід `відхилитиКандидатів()` (Лаб. 5) |
| П7 | Інваріант, рядок 6; передумова `AcceptCandidate` | `inv`, рядок 6; `pre` | Другий `alt` сценарію В (Лаб. 6) |
| П8 | Передумова `Delist` | `pre` операції `Delist` | Перехід `знятиЗПоказу()` (Лаб. 5) |
| П9 | Схема `ExpireReview` | Операція `ExpireReview` | Внутрішній перехід `минуло30Днів()` (Лаб. 5) |

**Відповідність діаграмі класів.**

| Елемент Лаб. 2 | Відповідник | Коментар |
|---|---|---|
| `КарткаМережі` | `LISTING`, `dom status` | Лише аспекти зіставлення |
| `Фасування` | `VARIANT` | Базовий тип |
| `Штрихкод` | `GTIN`, `owner` | Клас став функцією |
| `статусЗіставлення` | `status` | Додано значення `inReview`, у БД його немає |
| `КандидатЗіставлення` | `suggested`, `rejected` | Статуси `SUGGESTED` і `REJECTED` стали двома змінними, `ACCEPTED` виражено станом картки |
| `привʼязати(ф, оцінка)` | `AutoLink`, `LinkNewVariant` | Узгоджено |
| `прийнятиКандидата(к)` | `AcceptCandidate` | Узгоджено |
| `відвʼязати()` | `Unlink` | Узгоджено |
| `знятиЗПоказу()` | `Delist` | Узгоджено |
| `закритиМодерацію()` | `ExpireReview` | Додано після Лаб. 8 |

## 4. Узгодженість з попередніми лабами

| Елемент | Де вже є | Що змінилося |
|---|---|---|
| Клас `Listing` | Лаб. 2 | Назви й операції без змін |
| Стан «На модерації» | Лаб. 5 | Формалізовано як `inReview`, у БД це лише `PENDING` плюс кандидати |
| Рішення щодо Р2–Р4 | Лаб. 6 | Кандидати зберігаються під час зняття, зняту картку не зіставляють |

**Виявлені розбіжності.**

1. `exit / закритиКандидатів()` у Лаб. 5 суперечить рядку 2 інваріанта разом із H. Якщо зняття закриває кандидатів, а статус лишається `inReview`, картка опиняється на модерації без кандидатів. Специфікація зберігає кандидатів, отже дію слід перенести на переходи. Це зроблено в Лаб. 5: кандидатів створює й закриває перехід, а `entry` і `exit` лише показують картку в черзі модератора.
2. Значення `REJECTED` переліку `MatchStatus` у схемі БД ніде не присвоюється: модель обходиться чотирма статусами, а відмову виражає `rejected`. Його варто прибрати зі схеми.
3. Передумови `l? ∉ delisted` у коді немає ні для підтвердження, ні для пакета зіставлення. Це Р3 і Р4 із Лаб. 6.

Операції класу, виявлені в Лаб. 6, у Лаб. 2 вже внесено, нових класів ця робота не додала.

**Зміни після лабораторних 8–10.** Лаб. 8 показала, що бракує операції для переходу T3 з новим фасуванням (Р5), її додано як `LinkNewVariant`. Аналіз живучості там же дав правило П9 і операцію `ExpireReview` (Р4). Тест TC-16 Лаб. 10 нагадав про відрив від другого кандидата: у коді він є, а в специфікації його не було, тому `AutoLink` отримала вхід `m?`, а тип `ReviewScore` втратив верхню межу. Щоб правило відриву перевірялось і у VDM-SL, туди додано й `AutoLink`. Після змін VDMJ перевірив типи без помилок, усі 13 сценаріїв дали очікуваний результат.

## 5. Використання ШІ

Просив Claude Code скласти чернетку Z- і VDM-специфікації за кодом і попередніми лабами, а потім перевірити обов'язки доведення.

| Що було | Що зроблено |
|---|---|
| Рядок 6 інваріанта лише для кодів із власником | Під час доведення ОД3 знайдено контрприклад, рядок посилено умовою `codes l ⊆ dom owner` |
| Спроба закривати кандидатів у `Delist`, як у діаграмі станів | Відкинуто: це порушує рядок 2 і позначає пару відхиленою без рішення модератора |
| Параметр `st` у чернетці VDM-SL | VDMJ відхилив файл, бо це зарезервоване слово. Перейменовано на `stat` |
| Тип `Score`, який ніде не використовувався | VDMJ попередив про це, тип прибрано |

Відповідність коду перевірено за `moderation.service.ts` і `catalog-index.ts`.

## 6. Висновки

Формалізація знайшла помилку, яку діаграма станів приховувала: дія `exit` разом із псевдостаном історії дає картку на модерації без кандидатів. Це вдалося виявити лише тоді, коли правило «на модерації ⇔ є кандидати» записано інваріантом.

Вдалим виявилось рішення щодо зняття з показу. Окрема множина `delisted` замість значення статусу прибрала псевдостан H: підстан просто не змінюється. Частина правил, П1, П2 і П5, зникла з предикатів, бо їх виражають типи.

Доведення виправило саму специфікацію: слабший інваріант для штрихкодів не проходив ОД3. У передумові `AcceptCandidate` виявились умови двох видів, одні захищають інваріант, а `l? ∉ delisted` реалізує лише бізнес-правило. Саме цієї умови бракує в коді прототипу, а значення `REJECTED` у `MatchStatus` виявилось зайвим.

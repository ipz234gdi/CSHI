# Лабораторна робота №8. Формальна специфікація та верифікація моделі в Alloy

**Студент:** Грушевицький Денис, ІПЗ-23-4 · **Предметна область:** вебсистема моніторингу, агрегації та аналізу цін на споживчі товари OnniMart (див. [lab_1](../lab_1))

## 1. Мета

Автоматично перевірити модель зіставлення карток OnniMart в Alloy: структуру за діаграмою класів, поведінку за діаграмою станів, безпеку, досяжність і живучість. На цій основі скласти звіт верифікації з розбіжностями між моделями попередніх робіт.

## 2. Вихідні дані

Фрагмент той самий, що в Лаб. 7: картки мереж, кандидати на модерацію, фасування й штрихкоди. Статична частина додає облікові записи з Лаб. 2, а динамічна переносить в Alloy 6 схему стану `Matching` з Лаб. 7 і переходи діаграми станів `Listing` з Лаб. 5.

| Що використано | Звідки |
|---|---|
| Класи, множинності, узагальнення облікових записів | [Лаб2_діаграма_класів.puml](../lab_2/Лаб2_діаграма_класів.puml) |
| Стани й переходи `Listing` | [Лаб5_діаграма_станів.puml](../lab_5/Лаб5_діаграма_станів.puml) |
| Сценарії Б і В, розбіжності Р1–Р4 | [Лаб. 6](../lab06/lab06_report.md) |
| Схема стану `Matching`, інваріант, операції | [Лаб. 7](../lab07/lab07_report.md) |
| Назви | [glossary.md](../glossary.md): `Variant` це `ProductVariant`, `Gtin` це `Barcode` |

Усі команди запущено в Alloy Analyzer 6.2.0 з командного рядка (`exec`) з розв'язувачем Glucose. Результати збігаються з тим, що записано в `expect`.

## 3. Виконання

### 3.1. Статична модель (частина А)

Файл: [lab08_static.als](lab08_static.als)

```alloy
-- Lab 8, part A: static model of the OnniMart matching fragment (class diagram, lab 2).
-- Names follow glossary.md: Listing = КарткаМережі, ProductVariant = Фасування, etc.
module onnimart_static

-- Accounts: abstract class with two subclasses, the administrator is a kind of moderator (lab 2)
abstract sig Account {}
sig Customer, Moderator extends Account {}
sig Administrator extends Moderator {}

-- Enumerations from the schema
abstract sig MatchStatus {}
one sig Pending, AutoMatched, Confirmed extends MatchStatus {}
abstract sig CandidateStatus {}
one sig Suggested, Accepted, Rejected extends CandidateStatus {}

sig StoreChain { listings: set Listing }
sig Product {}
sig Gtin {}
sig ProductVariant {
  product: one Product,
  barcodes: set Gtin
}
sig Listing {
  matchStatus: one MatchStatus,
  matchedTo: lone ProductVariant,
  candidates: set MatchCandidate,
  pageGtins: set Gtin
}
sig MatchCandidate {
  candStatus: one CandidateStatus,
  proposed: lone ProductVariant,
  decidedBy: lone Moderator
}

-- Multiplicities that one field cannot express
fact ListingBelongsToOneChain {      -- StoreChain "1" *-- "0..*" Listing
  all l: Listing | one listings.l
}
fact CandidateBelongsToOneListing {  -- Listing "1" *-- "0..*" MatchCandidate
  all c: MatchCandidate | one candidates.c
}
fact ProductHasVariants {            -- Product "1" *-- "1..*" ProductVariant
  all p: Product | some product.p
}
fact GtinOfOneVariant {              -- ProductVariant "1" *-- "0..*" Barcode
  all g: Gtin | lone barcodes.g
}

-- Business rule P3 (lab 7): a listing has a variant iff it is matched
fact MatchedIffLinked {
  all l: Listing | some l.matchedTo iff l.matchStatus in AutoMatched + Confirmed
}

-- Constraint added to lab 2 after the counterexample to A2: {status = SUGGESTED implies variant is set}
fact SuggestedProposesVariant {
  all c: MatchCandidate | c.candStatus = Suggested implies some c.proposed
}

-- Typical situations
pred confirmedAfterReview {
  some l: Listing | l.matchStatus = Confirmed and #l.candidates = 2
    and some c: l.candidates | c.candStatus = Accepted and some c.decidedBy
}
run confirmedAfterReview for 3 expect 1

pred sameVariantInTwoChains {
  some disj l1, l2: Listing |
    l1.matchedTo = l2.matchedTo and some l1.matchedTo and listings.l1 != listings.l2
}
run sameVariantInTwoChains for 3 expect 1

-- A1: a candidate is never shared by two listings (follows from the composition)
assert CandidateNotShared {
  all disj l1, l2: Listing | no l1.candidates & l2.candidates
}
check CandidateNotShared for 5 expect 0

-- A2: a candidate waiting for the moderator always proposes some variant
assert SuggestedHasVariant {
  all c: MatchCandidate | c.candStatus = Suggested implies some c.proposed
}
check SuggestedHasVariant for 5 expect 0

-- A3: one barcode never leads to two different products
assert GtinLeadsToOneProduct {
  all g: Gtin | lone barcodes.g.product
}
check GtinLeadsToOneProduct for 5 expect 0

-- A4: a decided candidate has a moderator who decided it
assert DecidedByModerator {
  all c: MatchCandidate | c.candStatus in Accepted + Rejected implies some c.decidedBy
}
check DecidedByModerator for 5 expect 1

-- V1: validation question - can the same person moderate and administer?
run ModeratingAdministrator { some Administrator & Moderator } for 3 expect 1
```

Множинність «1» з боку цілого в композиціях не записати полем однієї сигнатури, тому для неї є факти: картка належить одній мережі, кандидат одній картці, фасування одному товару, штрихкод не більше ніж одному фасуванню. Бізнес-правило П3 з Лаб. 7 («картка має фасування тоді й лише тоді, коли зіставлена») теж записано фактом. Факт `SuggestedProposesVariant` і наслідування `Administrator` від `Moderator` з'явились після першого запуску, про це розділ 3.2. Поля в різних сигнатурах названо по-різному (`matchedTo`, `proposed`), інакше Alloy не розрізнив би `variant.v` для картки й кандидата.

| № | Команда | Межа | Результат | Висновок |
|---|---|---|---|---|
| С1 | `run confirmedAfterReview` | 3 | Екземпляр знайдено | Модель здійсненна, факти не суперечать один одному |
| С2 | `run sameVariantInTwoChains` | 3 | Екземпляр знайдено | Картки двох мереж можуть вести до одного фасування, для цього й існує каталог |
| С3 | `check CandidateNotShared` | 5 | Контрприкладу немає | Композицію картки й кандидатів виражено правильно |
| С4 | `check SuggestedHasVariant` | 5 | Контрприкладу немає; до виправлення Лаб. 2 був **контрприклад** | Кандидат на модерації завжди пропонує фасування (розділ 3.2) |
| С5 | `check GtinLeadsToOneProduct` | 5 | Контрприкладу немає | Один штрихкод веде до одного товару |
| С6 | `check DecidedByModerator` | 5 | **Контрприклад** | Рішення щодо кандидата не пов'язане з модератором (розділ 3.2) |
| С7 | `run ModeratingAdministrator` | 3 | Екземпляр знайдено; до виправлення Лаб. 2 **екземпляра не було** | Адміністратор може модерувати, як і в коді (розділ 3.2) |

### 3.2. Аналіз результатів статичної моделі

**Контрприклад до С4 (перший запуск).** Аналізатор знайшов найменший світ: одна мережа, одна картка в стані `Pending` і кандидат `Suggested`, у якого немає фасування.

Файл: [lab08_counterexample_structure.puml](lab08_counterexample_structure.puml)

```plantuml
@startuml
' Counterexample of Alloy Analyzer 6.2.0 to SuggestedHasVariant (lab08_static.als, check for 5)
title check SuggestedHasVariant: контрприклад

object "StoreChain0" as C0
object "Listing0" as L0 {
  matchStatus = Pending
  matchedTo = (немає)
}
object "MatchCandidate0" as K0 #FDE2E2 {
  candStatus = Suggested
  proposed = (немає)
  decidedBy = (немає)
}

C0 --> L0 : listings
L0 --> K0 : candidates

note bottom of K0
  Порушення: кандидат чекає на модератора,
  але не пропонує жодного фасування.
  Множинність 0..1 на діаграмі класів
  Лаб. 2 це дозволяє.
end note
@enduml
```

**Рішення:** помилка в моделі, а не в твердженні. Діаграма класів Лаб. 2 ставить на зв'язку `КандидатЗіставлення — Фасування` множинність `0..1`, бо рішення модератора мають переживати видалення фасування. Для вже вирішених кандидатів це правильно, а для тих, що чекають на рішення, ні. Код це правило тримає: `removeIfEmpty()` перед видаленням фасування видаляє його кандидатів у статусі `SUGGESTED`. До діаграми класів додано обмеження `{статус = SUGGESTED ⇒ фасування задане}`, а в модель однойменний факт `SuggestedProposesVariant`. Після цього С4 контрприкладу не має.

**Контрприклад до С6.** Аналізатор показав відхиленого кандидата без модератора. У коді так буває завжди: таблиця `match_candidates` не зберігає, хто ухвалив рішення, бо вся адмінка працює з одним токеном, а `unlink()` відхиляє пару взагалі без участі модератора. Асоціація `Модератор — КандидатЗіставлення` з Лаб. 2 у прототипі нічим не підкріплена. **Рішення:** це питання до замовника. Якщо для аудиту треба знати, хто вирішив, потрібне поле `decidedBy`. Якщо ні, асоціацію варто прибрати з діаграми класів.

**Немає екземпляра С7 (перший запуск).** Аналізатор ще й попереджає, що вираз `Administrator & Moderator` завжди порожній. Підкласи однієї абстрактної сигнатури не перетинаються, тож за діаграмою класів Лаб. 2 адміністратор не може модерувати пари. У прототипі ж обидві ролі працюють з тим самим адмін-токеном. **Рішення:** у коді адміністратор і так модерує, тому замість ролей вистачило змінити ієрархію. У Лаб. 1 і Лаб. 2 адміністратор тепер спеціалізація модератора, у моделі `sig Administrator extends Moderator`, і С7 знаходить екземпляр.

### 3.3. Динамічна модель (частина Б)

Файл: [lab08_dynamic.als](lab08_dynamic.als)

```alloy
-- Lab 8, part B: dynamic model of Listing (state diagram, lab 5) in Alloy 6.
-- The state is the Z schema Matching from lab 7; operations are the transitions of lab 5.
module onnimart_dynamic

abstract sig State {}
one sig Pending, AutoMatched, InReview, Confirmed extends State {}

abstract sig CrawlKind {}
one sig Full, Partial extends CrawlKind {}

-- The last finished crawl of the chain: set by the environment, not by Listing
one sig Crawl {
  var kind: one CrawlKind,
  var seenPercent: one Int
}

sig Variant {}
sig Gtin { var owner: lone Variant }
sig Listing {
  codes: set Gtin,                  -- barcodes found on the listing page
  score: one Int,                   -- best similarity from the matching engine, in percent
  margin: one Int,                  -- gap between the best and the second candidate, in percent
  var state: one State,
  var variant: lone Variant,
  var suggested: set Variant,       -- candidates with status SUGGESTED
  var rejected: set Variant         -- pairs the moderator or unlink() rejected
}
var sig Delisted in Listing {}

fact Ranges {
  all l: Listing | l.score >= 0 and l.score <= 100
  all l: Listing | l.margin >= 0 and l.margin <= l.score
  always (Crawl.seenPercent >= 0 and Crawl.seenPercent <= 100)
}

fun matched: set State { AutoMatched + Confirmed }

-- Invariant of the Z schema Matching (lab 7)
pred Inv {
  all l: Listing | some l.variant iff l.state in matched                    -- line 1, P3
  all l: Listing | some l.suggested iff l.state = InReview                  -- line 2, P4
  all l: Listing | no l.suggested & l.rejected                              -- line 3, P6
  all l: Listing | l.state = Confirmed implies
    (l.codes in owner.Variant and l.codes.owner in l.variant)              -- line 6, P7
}

pred init {
  all l: Listing | l.state = Pending
  no variant and no suggested and no rejected
  no Delisted and no owner
}

-- frame helpers
pred keepCatalog { owner' = owner }
pred keepVisibility { Delisted' = Delisted }

-- Transitions of the lab 5 state diagram
pred sure[l: Listing] { l.score >= 90 and l.margin >= 5 }

pred autoLink[l: Listing, v: Variant] {                         -- T2: barcode or (score >= 0.90 and margin >= 0.05)
  l.state = Pending and l not in Delisted and v not in l.rejected
  sure[l] or (some l.codes.owner and l.codes.owner = v)
  state' = state ++ l -> AutoMatched
  variant' = variant + l -> v
  owner' = owner + (l.codes - owner.Variant) -> v
  suggested' = suggested and rejected' = rejected and keepVisibility
}

pred linkNewVariant[l: Listing, v: Variant] {                   -- T3: score < 0.70, new variant
  l.state = Pending and l not in Delisted and l.score < 70
  no variant.v and no owner.v and v not in Listing.(suggested + rejected)
  state' = state ++ l -> AutoMatched
  variant' = variant + l -> v
  owner' = owner + (l.codes - owner.Variant) -> v
  suggested' = suggested and rejected' = rejected and keepVisibility
}

pred proposeCandidates[l: Listing] {                            -- T4: otherwise, score >= 0.70
  l.state = Pending and l not in Delisted
  l.score >= 70 and not sure[l]
  some l.suggested' and no l.suggested' & l.rejected            -- entry / create candidates
  all m: Listing - l | m.suggested' = m.suggested
  state' = state ++ l -> InReview
  variant' = variant and rejected' = rejected and keepCatalog and keepVisibility
}

pred acceptCandidate[l: Listing, v: Variant] {                  -- T6
  v in l.suggested and l not in Delisted
  (l.codes & owner.Variant).owner in v                          -- no foreign barcodes
  state' = state ++ l -> Confirmed
  variant' = variant + l -> v
  suggested' = suggested - l -> l.suggested
  rejected' = rejected + l -> (l.suggested - v)
  owner' = owner + (l.codes - owner.Variant) -> v
  keepVisibility
}

pred rejectCandidates[l: Listing] {                             -- T5
  l.state = InReview
  state' = state ++ l -> Pending
  suggested' = suggested - l -> l.suggested
  rejected' = rejected + l -> l.suggested
  variant' = variant and keepCatalog and keepVisibility
}

pred unlink[l: Listing] {                                       -- T7, T8
  some l.variant
  state' = state ++ l -> Pending
  variant' = variant - l -> l.variant
  rejected' = rejected + l -> l.variant
  suggested' = suggested and keepCatalog and keepVisibility
}

pred delist[l: Listing] {                                       -- T9: full crawl, seen >= 50 %
  l not in Delisted
  Crawl.kind = Full and Crawl.seenPercent >= 50
  Delisted' = Delisted + l
  state' = state and variant' = variant and suggested' = suggested
  rejected' = rejected and keepCatalog
}

pred relist[l: Listing] {                                       -- T10: back through H
  l in Delisted
  Delisted' = Delisted - l
  state' = state and variant' = variant and suggested' = suggested
  rejected' = rejected and keepCatalog
}

-- Business rule added after the liveness analysis: a card delisted for good leaves the queue
-- (internal transition minulo30Dniv() of the state Delisted in lab 5, ExpireReview in lab 7)
pred expireReview[l: Listing] {
  l in Delisted and l.state = InReview
  state' = state ++ l -> Pending
  suggested' = suggested - l -> l.suggested
  variant' = variant and rejected' = rejected and keepCatalog and keepVisibility
}

pred nothing {
  state' = state and variant' = variant and suggested' = suggested
  rejected' = rejected and keepCatalog and keepVisibility
}

pred step {
  nothing
  or (some l: Listing, v: Variant | autoLink[l, v] or linkNewVariant[l, v] or acceptCandidate[l, v])
  or (some l: Listing | proposeCandidates[l] or rejectCandidates[l] or unlink[l]
        or delist[l] or relist[l] or expireReview[l])
}

pred traces { init and always step }

-- B1. Safety: every operation keeps the invariant (proof obligations of lab 7)
check KeepsInvariant { traces implies always Inv } for 3 but 8 Int, 10 steps expect 0

-- B2. Safety: a rejected pair is never proposed again (P6)
check NoReproposal {
  traces implies always (all l: Listing | always (no l.rejected & l.suggested))
} for 3 but 8 Int, 10 steps expect 0

-- B3. Reachability: every state of the diagram, including Delisted
run ReachAllStates {
  traces
  eventually some state.AutoMatched
  eventually some state.InReview
  eventually some state.Confirmed
  eventually some Delisted
} for 3 but 8 Int, 10 steps expect 1

-- B4. Full scenario: review, confirmation, delisting and return through H
run ConfirmedSurvivesDelisting {
  traces
  some l: Listing | eventually (l.state = Confirmed and after eventually
    (l in Delisted and after eventually (l not in Delisted and l.state = Confirmed)))
} for 2 but 8 Int, 10 steps expect 1

-- B5. Liveness: a card on moderation eventually gets a decision
check ReviewEnds {
  traces implies all l: Listing | always (l.state = InReview implies eventually l.state != InReview)
} for 2 but 8 Int, 10 steps expect 1

-- F1. Fairness of the moderator: a card that keeps returning to the queue gets a decision
pred decision[l: Listing] { (some v: Variant | acceptCandidate[l, v]) or rejectCandidates[l] }
pred ModeratorFair {
  all l: Listing |
    (always eventually (l.state = InReview and l not in Delisted)) implies always eventually decision[l]
}
check ReviewEndsWithFairModerator {
  (traces and ModeratorFair) implies
    all l: Listing | always (l.state = InReview implies eventually l.state != InReview)
} for 2 but 8 Int, 10 steps expect 1

-- F2. Business rule: a card delisted for good leaves the queue
pred ExpiryRule {
  all l: Listing |
    (eventually always (l in Delisted and l.state = InReview)) implies always eventually expireReview[l]
}
check ReviewEndsWithRule {
  (traces and ModeratorFair and ExpiryRule) implies
    all l: Listing | always (l.state = InReview implies eventually l.state != InReview)
} for 2 but 8 Int, 10 steps expect 0

-- B6. Mutation: acceptCandidate without the foreign barcode condition
pred acceptNoBarcodeCheck[l: Listing, v: Variant] {
  v in l.suggested and l not in Delisted
  -- (l.codes & owner.Variant).owner in v
  state' = state ++ l -> Confirmed
  variant' = variant + l -> v
  suggested' = suggested - l -> l.suggested
  rejected' = rejected + l -> (l.suggested - v)
  owner' = owner + (l.codes - owner.Variant) -> v
  keepVisibility
}
check MutantKeepsInvariant {
  (init and always (step or some l: Listing, v: Variant | acceptNoBarcodeCheck[l, v]))
    implies always Inv
} for 3 but 8 Int, 10 steps expect 1
```

Змінні стану: поля `state`, `variant`, `suggested`, `rejected` картки, поле `owner` штрихкоду й змінна сигнатура `Delisted`. Зняття з показу зроблено окремою множиною, як і в Лаб. 7: картка зберігає підстан, і повернення через H не потребує окремої пам'яті. Оцінка схожості `score`, відрив `margin` від другого кандидата й частка побачених карток `seenPercent` це цілі числа до 100, тому всі команди мають межу `8 Int` (від −128 до 127). Без неї умова `score >= 90` «загорнулася» б за модулем 16.

Спершу оцінка була параметром кожної операції, і крок містив квантор `some s: Int`. Перевірка безпеки з такою моделлю не завершилася за 10 хвилин. Тоді оцінку зроблено полем картки, яке рахує рушій зіставлення, а частку побачених карток змінною обходу `Crawl`, і перевірка стала тривати близько 20 с. Після додавання відриву `margin` вона триває близько 26 с.

| Операція Alloy | Перехід Лаб. 5 | Операція Лаб. 7 |
|---|---|---|
| `autoLink` | T2: Очікує → Зіставлена автоматично [штрихкод або (≥ 0,90 і відрив ≥ 0,05)] | `AutoLink` |
| `linkNewVariant` | T3: Очікує → Зіставлена автоматично [< 0,70] | `LinkNewVariant` (додано за Р5) |
| `proposeCandidates` | T4: Очікує → На модерації [інакше, ≥ 0,70] | `ProposeCandidates` |
| `acceptCandidate` | T6: На модерації → Підтверджена | `AcceptCandidate` |
| `rejectCandidates` | T5: На модерації → Очікує | `RejectCandidates` |
| `unlink` | T7, T8: Зіставлена / Підтверджена → Очікує | `Unlink` |
| `delist` | T9: Актуальна → Знята [повний обхід і ≥ 50 %] | `Delist` |
| `relist` | T10: Знята → H | `Relist` |
| `expireReview` | Внутрішній перехід `минуло30Днів()` стану «Знята з показу» | `ExpireReview` (додано за Р4) |
| `nothing` | Порожній крок | - |

Внутрішній перехід `зафіксуватиЦіну()` не змінює жодного змодельованого поля, тому його поглинає порожній крок. Кожна операція має повну рамку для всіх шести змінних системи. Поля `Crawl` рамки не мають навмисно: це вхід від оточення, він може змінюватися на будь-якому кроці.

### 3.4. Результати перевірок динамічної моделі

| № | Властивість | Вид | Команда і межа | Результат | Висновок |
|---|---|---|---|---|---|
| Д1 | Операції зберігають інваріант `Matching` | Безпека | `check KeepsInvariant for 3 but 8 Int, 10 steps` | Контрприкладу немає (≈ 26 с) | Обов'язки доведення Лаб. 7 підтверджено для всіх 9 операцій, а не лише для двох, як вручну |
| Д2 | Відхилену пару ніколи не пропонують знову | Безпека | `check NoReproposal …` | Контрприкладу немає | Правило П6 тримається |
| Д3 | Досяжні всі стани, зокрема «Знята з показу» (`Pending` початковий) | Досяжність | `run ReachAllStates for 3 but 8 Int, 10 steps` | Екземпляр знайдено | «Мертвих» станів немає, Д1 не порожня істина |
| Д4 | Підтверджена картка зникає й повертається підтвердженою | Сценарій | `run ConfirmedSurvivesDelisting for 2 …` | Екземпляр знайдено | Повернення через H працює |
| Д5 | Картка на модерації колись отримує рішення | Живучість | `check ReviewEnds for 2 …` | **Контрприклад** | Модератор може ніколи не прийти, потрібне припущення |
| Д6 | Те саме за справедливості модератора | Живучість | `check ReviewEndsWithFairModerator …` | **Контрприклад** | Знята з показу картка висить у черзі (розділ 3.5) |
| Д7 | Те саме з правилом `ExpiryRule` | Живучість | `check ReviewEndsWithRule …` | Контрприкладу немає, також для 3 і 12 кроків | Живучість досягається лише з новим правилом |
| Д8 | Мутант без перевірки штрихкодів | Мутація | `check MutantKeepsInvariant for 3 …` | **Контрприклад** | Перевірка безпеки бачить відсутню умову |

**Мутаційний експеримент.** Предикат `acceptNoBarcodeCheck` повторює `acceptCandidate`, але з закоментованою умовою «штрихкоди картки не належать іншому фасуванню». Аналізатор знайшов трасу з трьох кроків:

| Крок | Операція | Стан після кроку |
|---|---|---|
| 0 | - | Listing0 має штрихкоди Gtin0 і Gtin2, Listing2 має Gtin1 і Gtin2, спільний Gtin2 |
| 1 | `proposeCandidates[Listing0]` (оцінка 84) | Listing0 на модерації, кандидат Variant0 |
| 2 | `autoLink[Listing2, Variant1]` (оцінка 94, відрив 92) | Listing2 зіставлено з Variant1, штрихкоди Gtin1 і Gtin2 тепер належать Variant1 |
| 3 | `acceptNoBarcodeCheck[Listing0, Variant0]` | **Listing0 підтверджено з Variant0, хоча її штрихкод Gtin2 належить Variant1: порушено рядок 6 інваріанта (П7)** |

Це той самий конфлікт, від якого захищає другий `alt` сценарію В Лаб. 6: код відповідає `ConflictError`. Отже, успіх Д1 не випадковий.

### 3.5. Аналіз живучості

Властивість Д5 «картка на модерації колись отримує рішення» має тривіальний контрприклад: картку запропоновано модератору, і далі нічого не відбувається. Модератор живий учасник, тому потрібне припущення про оточення.

- **F1. Справедливість модератора.** Якщо картка нескінченно часто буває на модерації й не знята з показу, модератор нескінченно часто ухвалює щодо неї рішення. Це сильна справедливість: черга модерації в адмінці показує картки, тож рано чи пізно модератор до них дійде.

Навіть із F1 аналізатор знайшов контрприклад Д6, трасу-«ласо» зі станом, що повторюється:

Файл: [lab08_counterexample_liveness.puml](lab08_counterexample_liveness.puml)

```plantuml
@startuml
' Counterexample of Alloy Analyzer 6.2.0 to ReviewEndsWithFairModerator (lab08_dynamic.als)
' Lasso trace: state 2 repeats forever
title check ReviewEndsWithFairModerator: траса-контрприклад
hide empty description

state "Стан 0" as S0 : Listing0: Pending, score = 88\nDelisted = {}
state "Стан 1" as S1 : Listing0: InReview\nsuggested = {Variant0}
state "Стан 2 (повторюється)" as S2 #FDE2E2 : Listing0: InReview\nsuggested = {Variant0}\nDelisted = {Listing0}

[*] --> S0
S0 --> S1 : proposeCandidates[Listing0]
S1 --> S2 : delist[Listing0]\nFull, 100 %
S2 --> S2 : nothing

note bottom of S2
  Справедливість модератора виконується:
  картка не буває «на модерації й не знята» нескінченно часто,
  тож модератор нічого не зобов'язаний робити.
  Картка висить у черзі модерації вічно.
end note
@enduml
```

Картку запропонували модератору, а потім вона зникла з сайту й більше не повертається. F1 не зобов'язує модератора нічого робити, бо картка вже не «на модерації й не знята». Модель за Лаб. 7 зберігає кандидатів знятої картки, і вона висить у стані «На модерації» вічно. Те саме в коді: `delistMissing()` не чіпає кандидатів, а черга модерації не фільтрує `delistedAt` (Р2 і Р3 Лаб. 6).

**Рішення:** це питання до замовника, з якого виходить нове бізнес-правило. Картка, знята з показу понад 30 днів, виходить із черги модерації: її кандидати закриваються як прострочені, а не як відхилені, щоб пару можна було запропонувати знову, коли товар повернеться. У моделі це операція `expireReview` і припущення **F2** `ExpiryRule`: якщо картка зрештою назавжди лишається знятою й на модерації, правило нескінченно часто спрацьовує. З F1 і F2 властивість Д7 виконується в межах аналізу.

Перший запис F2 був хибним: «колись спрацює `expireReview`». Аналізатор знайшов трасу, де правило спрацювало один раз на початку, картку потім повернули й знову запропонували, вона зникла вдруге й зависла. Правильна форма слабкої справедливості це «нескінченно часто» (`always eventually`), після виправлення контрприкладів немає.

### 3.6. Звіт верифікації

**Таблиця перевірок** зведена в розділах 3.1 і 3.4: 15 команд. Зараз контрприклади дають чотири з них: С6 і Д8 знаходять дефекти, а Д5 і Д6 вимагали припущень про оточення. Перший запуск дав ще контрприклад С4 і порожній С7, обидва усунуто зміною Лаб. 2. Кожна перевірка безпеки має поруч успішний `run`, тож порожньої істини немає.

**Таблиця узгодженості моделей.**

| № | Розбіжність | Де виявлено | Тип | Пропозиція щодо усунення |
|---|---|---|---|---|
| Р1 | Діаграма класів дозволяє кандидата на модерації без фасування | С4 | Дефект моделі (Лаб. 2) | Обмеження на `КандидатЗіставлення`. **Усунено** в Лаб. 2 |
| Р2 | Асоціація «модератор розглядає кандидата» не має відповідника в коді | С6 | Питання до замовника | Поле `decidedBy` або прибрати асоціацію з Лаб. 2 |
| Р3 | Адміністратор і модератор не перетинаються, а в коді це одна роль | С7 | Дефект моделі (Лаб. 1, 2) | Адміністратор як спеціалізація модератора. **Усунено** в Лаб. 1 і 2 |
| Р4 | Знята з показу картка лишається на модерації назавжди | Д6 | Дефект вимог | Правило «закрити модерацію знятої понад 30 днів». **Усунено**: Лаб. 2, 4, 5, 7 і BPMN Лаб. 10 |
| Р5 | У Лаб. 7 немає операції для переходу T3 «нове фасування» | Побудова динамічної моделі | Свідоме спрощення Лаб. 7 | `LinkNewVariant` у Z і VDM-SL. **Усунено** в Лаб. 7 |
| Р6 | Лаб. 4 знімає зниклі картки після кожного обходу, а Лаб. 5 і код лише після повного з ≥ 50 % | Передумова `delist` | Дефект моделі (Лаб. 4) | Вузол рішення перед зняттям. **Усунено** в Лаб. 4 і BPMN Лаб. 10 |
| Р7 | Перехід T6 у Лаб. 5 не має умови «штрихкоди не чужі», а без неї інваріант порушується | Д8 | Дефект моделі (Лаб. 5) | Охоронна умова, як у Р1 Лаб. 6. **Усунено** в Лаб. 5 |

### 3.7. Перевірка відповідності вимогам завдання

| Вимога | Де виконано |
|---|---|
| ≥ 5 сигнатур, абстрактна з двома підсигнатурами, перелічуваний тип, ≥ 3 множинності | 18 сигнатур; `Account` → `Customer`, `Moderator` → `Administrator`; `MatchStatus`, `CandidateStatus`; `one`, `lone`, `set` |
| ≥ 3 факти, серед них бізнес-правило | 4 факти множинностей, `MatchedIffLinked` (П3) і `SuggestedProposesVariant` |
| ≥ 2 `run` з `expect 1` | С1, С2 |
| ≥ 3 твердження, ≥ 1 контрприклад з аналізом | С3–С6, контрприклад С6 і контрприклад С4 першого запуску (розділ 3.2) |
| ≥ 3 змінні, початковий стан, ≥ 6 операцій (≥ 5 переходів), рамка, порожній крок | 6 змінних системи й 2 змінні оточення (`Crawl`), `init`, 9 операцій, 8 з них переходи Лаб. 5, `nothing` |
| Інваріант ≥ 4 умов з Лаб. 7, перевірка безпеки | 4 умови; Д1 |
| Досяжність усіх станів і повний сценарій | Д3, Д4 |
| Живучість з припущеннями справедливості | Д5–Д7, F1, F2 і правило `expireReview` |
| Мутаційний експеримент | Д8, траса з трьох кроків |
| Таблиця перевірок ≥ 8 рядків | 15 рядків (розділи 3.1, 3.4) |
| Таблиця узгодженості ≥ 4 розбіжності з типом | Р1–Р7 |
| Файли моделей | `lab08_static.als`, `lab08_dynamic.als` |

Знімків екрана візуалізатора немає: за рекомендаціями курсу контрприклади подано діаграмами PlantUML, складеними за виводом аналізатора.

## 4. Узгодженість з попередніми лабами

| Елемент | Де вже є | Що змінилося |
|---|---|---|
| Інваріант і операції `Matching` | Лаб. 7 | Перенесено в Alloy; `LinkNewVariant`, `ExpireReview` і відрив у `AutoLink` згодом додано й у Лаб. 7 |
| Стани `Listing` | Лаб. 5 | Умову T6 доповнено (Р7), додано внутрішній перехід `минуло30Днів()` (Р4) |
| Класи, множинності | Лаб. 2 | Р1 і Р3 усунено, Р2 чекає відповіді замовника |
| Операція `expireReview` | - | Нове правило; внесено в Лаб. 2 (`закритиМодерацію()`), 4, 5, 7 і BPMN Лаб. 10 |

## 5. Використання ШІ

Claude Code склав чернетки обох моделей за Лаб. 2, 5 і 7, а я запускав їх в аналізаторі й розбирав результати.

| Що було в чернетці | Що знайшов аналізатор або перевірка | Що зроблено |
|---|---|---|
| Пропозиція кандидатів з параметром `vs: set Variant` у кроці | Помітив ще до запуску: такий квантор вищого порядку Alloy не аналізує | Нове значення `suggested` задається в постумові операції |
| Оцінка як параметр `Int` кожної операції | Перевірка безпеки не завершилась за 10 хв | Оцінка стала полем картки, частка побачених змінною обходу |
| Правило F2 «колись спрацює `expireReview`» | Контрприклад: правило спрацювало раз, а картка зависла вдруге | Записано як «нескінченно часто» |

## 6. Висновки

Автоматична верифікація підтвердила те, що в Лаб. 7 доведено вручну лише для двох операцій: усі дев'ять операцій зберігають інваріант у межах трьох карток і десяти кроків. Мутація показала, що це не випадковість: без умови про чужі штрихкоди аналізатор за три кроки знаходить порушення.

Найціннішою виявилась живучість. Ні діаграма станів, ні діаграми послідовності не показували, що знята з показу картка може назавжди лишитися на модерації. Аналізатор знайшов цю ситуацію навіть за справедливого модератора, і з неї вийшло нове бізнес-правило, яке тепер є в BPMN Лаб. 10.

Статична модель дала три питання до діаграми класів. Обмеження для кандидата й наслідування адміністратора від модератора вже внесено в Лаб. 1 і 2, а облік того, хто вирішив пару, може вирішити лише замовник. Аналізатор знайшов помилку й у моїй власній формулі справедливості, тож перевіряти варто не тільки модель, а й припущення про оточення.

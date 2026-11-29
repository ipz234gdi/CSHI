# Словник моделі OnniMart

Лаби 2–5 здані українською, з Лаб. 6 назви в коді моделей пишуться латиницею. Цей словник зв'язує обидва написання: одна сутність має одну назву кожною мовою. Повні описи класів лежать у [Лаб2_діаграма_класів.puml](lab_2/Лаб2_діаграма_класів.puml) та [Лаб2_керівні_класи.puml](lab_2/Лаб2_керівні_класи.puml).

## Класи предметної області

| Лаб. 2–5 | Лаб. 6+ | Атрибути (Лаб. 6+) | Операції: Лаб. 2–5 → Лаб. 6+ |
|---|---|---|---|
| `ОбліковийЗапис` {abstract} | `Account` | `email`, `passwordHash`, `locale` | `увійти` → `login`, `змінитиПароль` → `changePassword` |
| `Покупець` | `Customer` | `country`, `minDiscountPercent`, `favouriteChains`, `notificationChannels` | `підписатися` → `subscribe`, `отриматиСповіщення` → `getNotifications` |
| `Модератор` | `Moderator` | `processedPairs`, `rejectedPairs`, `catalogLanguages` | `підтвердитиПару` → `confirmPair`, `відхилитиПару` → `rejectPair` |
| `Адміністратор` (нащадок `Модератор`) | `Administrator` | `accessLevel`, `managedCountries`, `lastLogin` | `налаштуватиМережу` → `configureChain`, `переглянутиМетрики` → `viewMetrics` |
| `Відстежуваний` «interface» | `Trackable` | - | `мінімальнаЦіна` → `minPrice`, `історіяЦін` → `priceHistory` |
| `Підписка` | `Subscription` | `targetPrice`, `chains`, `notifyPromos`, `active` | `перевіритиУмову` → `checkCondition`, `деактивувати` → `deactivate` |
| `Сповіщення` | `Notification` | `type`, `channel`, `title`, `sentAt` | `надіслати` → `send`, `позначитиПрочитаним` → `markRead` |
| `Країна` | `Country` | `code`, `name`, `currency` | `форматуватиЦіну` → `formatPrice`, `отриматиМережі` → `getChains` |
| `ТорговельнаМережа` | `StoreChain` | `slug`, `name`, `site`, `status`, `crawlDelayMs` | `запуститиЗбір` → `startScrape`, `змінитиСтатус` → `changeStatus`, `маєАктивнийСеанс` → `hasActiveRun` |
| `СеансЗбору` | `ScrapeRun` | `status`, `trigger`, `startedAt`, `itemsSeen`, `itemsChanged` | `завершити` → `finish`, `сформуватиЗвіт` → `buildReport` |
| `КарткаМережі` | `Listing` | `externalId`, `rawName`, `currentPrice`, `unitPrice`, `matchStatus` | `зафіксуватиЦіну` → `recordPrice`, `привʼязати` → `link`, `відвʼязати` → `unlink`, `запропонуватиКандидата` → `proposeCandidate`, `прийнятиКандидата` → `acceptCandidate`, `відхилитиКандидатів` → `rejectCandidates`, `знятиЗПоказу` → `delist`, `чужіШтрихкоди` → `foreignBarcodes`, `закритиМодерацію` → `closeReview` |
| `ЗнімокЦіни` | `PriceSnapshot` | `price`, `regularPrice`, `promoType`, `recordedAt` | `глибинаЗнижки` → `discountDepth`, `чиАкційна` → `isPromo` |
| `КандидатЗіставлення` | `MatchCandidate` | `score`, `status`, `decidedAt` | `прийняти` → `accept`, `відхилити` → `reject`, `чиАктуальний` → `isActual` |
| `Категорія` | `Category` | `name`, `slug`, `/level` | `додатиПідкатегорію` → `addSubcategory`, `отриматиШлях` → `getPath` |
| `Бренд` | `Brand` | `name`, `slug`, `manufacturer` | `нормалізуватиНазву` → `normalizeName`, `отриматиТовари` → `getProducts` |
| `Товар` | `Product` | `name`, `slug`, `flavour`, `attributes` | `додатиФасування` → `addVariant`, `мінімальнаЦіна` → `minPrice`, `історіяЦін` → `priceHistory` |
| `Фасування` | `ProductVariant` | `measure`, `netQuantity`, `packCount`, `isWeighted`, `label` | `цінаЗаОдиницю` → `unitPrice`, `додатиШтрихкод` → `addBarcode`, `мінімальнаЦіна` → `minPrice`, `історіяЦін` → `priceHistory` |
| `Штрихкод` | `Barcode` | `gtin`, `source`, `createdAt` | `нормалізувати` → `normalize`, `перевіритиКонтрольнуЦифру` → `checkDigit` |

## Керівні класи

| Лаб. 2–5 | Лаб. 6+ | Операції: Лаб. 2–5 → Лаб. 6+ |
|---|---|---|
| `СервісНадходжень` | `IngestionService` | `обробитиПодію` → `handleRunEvent`, `зберегтиКартку` → `saveListing`, `нормалізувати` → `normalize`, `знятиЗниклі` → `delistMissing` |
| `СервісЗіставлення` | `MatchingService` | `запланувати` → `schedule`, `завантажитиНезіставлені` → `loadPending` |
| `СервісМодерації` | `ModerationService` | `прийнятиКандидата` → `acceptCandidate`, `відхилитиКандидатів` → `rejectCandidates`, `відвʼязати` → `unlink` |
| `ІндексКаталогу` | `CatalogIndex` | `додатиФасування` → `addVariant`, `вирішити` → `decide` |

## Стани `Listing`

| Лаб. 5 | Лаб. 6+ | Лаб. 7 (Z / VDM-SL) |
|---|---|---|
| Очікує зіставлення | `Pending` | `pending` / `<Pending>` |
| Зіставлена автоматично | `AutoMatched` | `autoMatched` / `<AutoMatched>` |
| На модерації | `InReview` | `inReview` / `<InReview>` |
| Підтверджена модератором | `Confirmed` | `confirmed` / `<Confirmed>` |
| Знята з показу | `Delisted` | множина `delisted` |

## Зовнішні учасники й черги (Лаб. 3)

| Лаб. 3 | Лаб. 6+ |
|---|---|
| Планувальник збору | `Scheduler` |
| Збирач даних (Rust) | `Scraper` |
| Сайт торговельної мережі | `ChainSite` |
| Веб-клієнт | `WebClient` |
| Черга `scraper:results`, `IScrapeResults` | `ScrapeResults` |
| Черга `matching:requests`, `IMatchingRequests` | `MatchingRequests` |
| Meilisearch | `Meilisearch` |

## Скорочені назви в Лаб. 8–10

| Назва | Що означає |
|---|---|
| `Variant` (Alloy, Лаб. 8) | `ProductVariant`, `Фасування` |
| `Gtin`, поле `owner` (Alloy, Лаб. 8) | `Barcode`, `Штрихкод`; `owner` означає фасування, якому належить код |
| `State`: `Pending`, `AutoMatched`, `InReview`, `Confirmed`; `Delisted` | Стани `Listing` з Лаб. 5 |
| `expireReview` (Alloy, Лаб. 8), `ExpireReview` (Лаб. 7) | Правило «закрити модерацію картки, знятої понад 30 днів»: внутрішній перехід `минуло30Днів()` у Лаб. 5, метод `закритиМодерацію()` → `closeReview` у Лаб. 2 |
| `chainDeleted()` (Лаб. 10) | Подія «мережуВидалено()» з Лаб. 5 |
| Модулі `scraper`, `catalog`, `accounts`, … (Лаб. 9) | Nest-модулі `apps/api/src/modules` прототипу, не класи моделі |

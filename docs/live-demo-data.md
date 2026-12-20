# Demo data on the live database - exact record

Written 2026-12-20 06:20 EET by the design task, at Abdoo's request, so the walkthrough data
can be removed later without guessing. **This is a record, not a cleanup script.** Nothing was
deleted or changed while writing it, and no cleanup command exists yet.

## Which database

| | |
|---|---|
| Provider | Neon (Postgres) |
| Project | `erp-test`, project id `sweet-rice-69074697` |
| Branch | `br-steep-unit-bhknkluw` (labelled "production", the default branch) |
| Database | `neondb`, owner role `neondb_owner` (confirmed with `current_database()` / `current_user`) |
| Console | https://console.neon.tech/app/projects/sweet-rice-69074697/branches/br-steep-unit-bhknkluw/sql-editor?database=neondb |
| Serves | Render web service `chemflow-test` (srv-dcjh66lbedkc73fk48fg) at https://chemflow-test.onrender.com |

The rows were inserted through the Neon SQL editor between 03:24 and 03:35 EET on 2026-12-20.
The list below was read back from that same database at 06:17 EET on 2026-12-20.

## What is real and what is demo

Only one table holds both real and demo rows: `plants`. Everything else on this database is
demo data - there are no real materials, suppliers, deliveries or factory rows on live at all.

| Table | Real rows | Demo rows | Total |
|---|---|---|---|
| plants | 12 | 1 | 13 |
| materials | 0 | 4 | 4 |
| material_storages | 0 | 3 | 3 |
| suppliers | 0 | 2 | 2 |
| material_tests | 0 | 5 | 5 |
| material_specifications | 0 | 5 | 5 |
| raw_material_deliveries | 0 | 4 | 4 |
| inventory_transactions | 0 | 5 | 5 |
| raw_material_samples | 0 | 1 | 1 |
| raw_material_analysis | 0 | 2 | 2 |
| factory_process_stages, factory_process_readings, factory_process_analysis_results, factory_process_stage_tests, factory_test_definitions, factory_tons, factory_output_readings, factory_conformity_rules, lab_samples | 0 | 0 | 0 |

The 12 real plants, so a later step can prove it is not touching them:
ids 13 Dcp, 14 G SOP, 15 SOP H, 16 SOP D, 17 SOP C, 18 SOP B, 19 SOP A, 20 SA 600, 21 SA 200,
22 PA, 23 GCC2, 24 GCC1. The demo plant is id **25**, the highest id, and the only plant whose
name starts with `TEST-`.

There is also exactly one `auth_user` on this database (the real login). No demo users were
created; every demo row has `user_id = NULL`.

No table was created on live. The public schema contains only the application's own tables.

## Every demo row, by table and primary key

Primary keys are the live values as read back on 2026-12-20 06:17 EET.

### plants - 1 row
| pk | plant_name | product_type |
|---|---|---|
| 25 | TEST-DCP | DCP |

### materials - 4 rows
| pk | material_code | material_name |
|---|---|---|
| 1 | TEST-RM-PR | حجر فوسفات (TEST) |
| 2 | TEST-RM-HCL | حمض هيدروكلوريك (TEST) |
| 3 | TEST-RM-LM | حجر جيري (TEST) |
| 4 | TEST-RM-W | مياه عملية (TEST) |

### material_storages - 3 rows
| pk | storage_code | storage_name | material_id |
|---|---|---|---|
| 1 | TEST-ST-ROCK | TEST-مخزن الخام | 1 |
| 2 | TEST-ST-HCL | TEST-مخزن الحمض | 2 |
| 3 | TEST-ST-LIME | TEST-مخزن الجير | 3 |

### suppliers - 2 rows
| pk | supplier_code | supplier_name |
|---|---|---|
| 1 | TEST-SUP-A | مورد تجريبي أ - TEST SUPPLIER A |
| 2 | TEST-SUP-B | مورد تجريبي ب - TEST SUPPLIER B |

### material_tests - 5 rows
| pk | test_code | test_name | material_id |
|---|---|---|---|
| 1 | TEST-PR-MOIST | Moisture % | 1 |
| 2 | TEST-PR-P2O5 | P2O5 % | 1 |
| 3 | TEST-HCL-CONC | Concentration % | 2 |
| 4 | TEST-LM-CACO3 | CaCO3 % | 3 |
| 5 | TEST-W-PH | pH | 4 |

### material_specifications - 5 rows
| pk | material_id | test_id |
|---|---|---|
| 1 | 1 | 2 |
| 2 | 1 | 1 |
| 3 | 2 | 3 |
| 4 | 3 | 4 |
| 5 | 4 | 5 |

### raw_material_deliveries - 4 rows
| pk | vehicle_number | decision | material_id | storage_id | supplier_id |
|---|---|---|---|---|---|
| 1 | TEST-5678 | rejected | 2 | 2 | 2 |
| 2 | TEST-1234 | accepted | 1 | 1 | 1 |
| 3 | TEST-9012 | accepted_with_deduction | 3 | 3 | 1 |
| 4 | TEST-7788 | accepted | 1 | 1 | 1 |

### inventory_transactions - 5 rows
| pk | movement_type | quantity_tons | plant_id | material_id | storage_id | reference_delivery_id |
|---|---|---|---|---|---|---|
| 1 | in | 25.500 | NULL | 1 | 1 | 2 (TEST-1234) |
| 2 | in | 27.750 | NULL | 3 | 3 | 3 (TEST-9012, after the 7.5% deduction) |
| 3 | in | 10.000 | NULL | 1 | 1 | 4 (TEST-7788) |
| 4 | out | 12.500 | 25 (TEST-DCP) | 1 | 1 | NULL |
| 5 | adjustment | -1.500 | NULL | 1 | 1 | NULL |

### raw_material_samples - 1 row
| pk | sample_stage | sampled_by | delivery_id | material_id | lab_sample_id |
|---|---|---|---|---|---|
| 1 | receipt | TEST-SEED | 2 (TEST-1234) | 1 | NULL |

### raw_material_analysis - 2 rows
| pk | test_id | result | sample_id |
|---|---|---|---|
| 1 | 1 (TEST-PR-MOIST) | 2.000 | 1 |
| 2 | 2 (TEST-PR-P2O5) | 30.400 | 1 |

Total: 32 demo rows.

## How they point at each other

```
plants(25 TEST-DCP)
  ^-- inventory_transactions(4).plant_id

materials(1,2,3,4)
  ^-- material_storages(1,2,3).material_id
  ^-- material_tests(1..5).material_id
  ^-- material_specifications(1..5).material_id
  ^-- raw_material_deliveries(1..4).material_id
  ^-- inventory_transactions(1..5).material_id
  ^-- raw_material_samples(1).material_id

material_tests(1..5)
  ^-- material_specifications(1..5).test_id
  ^-- raw_material_analysis(1,2).test_id

material_storages(1,2,3)
  ^-- raw_material_deliveries(1..4).storage_id
  ^-- inventory_transactions(1..5).storage_id

suppliers(1,2)
  ^-- raw_material_deliveries(1..4).supplier_id

raw_material_deliveries(1..4)
  ^-- inventory_transactions(1,2,3).reference_delivery_id
  ^-- raw_material_samples(1).delivery_id

raw_material_samples(1)
  ^-- raw_material_analysis(1,2).sample_id
```

Every one of these foreign keys is declared `NO ACTION` on delete in the live schema, so a
delete in the wrong order fails rather than cascading. Children first, in this order:

1. `raw_material_analysis` (1, 2)
2. `raw_material_samples` (1)
3. `inventory_transactions` (1, 2, 3, 4, 5)
4. `raw_material_deliveries` (1, 2, 3, 4)
5. `material_specifications` (1, 2, 3, 4, 5)
6. `material_storages` (1, 2, 3)
7. `material_tests` (1, 2, 3, 4, 5)
8. `materials` (1, 2, 3, 4)
9. `suppliers` (1, 2)
10. `plants` (25 TEST-DCP)

Two references to keep in mind when the cleanup is written: `raw_material_samples.lab_sample_id`
is NULL here, so nothing in `lab_samples` depends on the sample; and `factory_process_readings`,
`factory_process_analysis_results` and the rest of the factory tables are empty, so no reaction
stage rows point at the demo plant.

## How it was created, for the record

All inserts were run by hand in the Neon SQL editor as one-off statements, never from the
application, a management command, a seed script or the deploy path. They were written to be
idempotent (`where not exists ...` / `on conflict do nothing`), which is why re-running them
created nothing new. The SQL text is still in the Neon SQL editor's History list for this branch
(the entries between 03:24 and 03:35 on 2026-12-20), which is where the exact statements for the
materials, suppliers, tests and specifications can be recovered if needed.

## Not covered by this record

The reaction-stage demo data used for the design work (stages, a reading with three results)
lives only in the local development database, not on live. Nothing was created in the factory
tables on live, so there is nothing to remove there.

## Schema and configuration changes made on live (not demo data)

These are deliberate product changes that the live deploy applies. They are recorded here so a
later cleanup step does not mistake them for demo rows, and does not drop them.

| What | Where | State |
|---|---|---|
| `factory_tanks`, `factory_tank_samples`, `factory_tank_sample_results` | new tables (factory migration 0028) | created empty, no rows |
| `raw_material_deliveries.status` | new column, choices وصلت / اتعملها عينة / اتقرر, default `arrived` (raw_materials migration 0009) | backfilled from existing rows: a row that already carries a decision became `decided`, one with a sample and no decision became `sampled`, everything else `arrived`. On live every delivery already carried a decision, so all four demo rows are `decided` |
| `auth_group` roles: الأمن العام، المعمل، مراقبة الجودة، الاستلام والتخزين، الصرف للمصنع، مشرف المخازن | created by raw_materials migrations 0006 and 0008 | these are the roles the user asked for, not demo data - keep them |
| two permissions `raw_materials.receive_stock`, `raw_materials.issue_stock` | created with the InventoryTransaction model options (raw_materials migration 0007) | part of the role scheme, keep |

No demo row was added to live by any of these. The four demo deliveries keep the values they had;
only their new `status` column was filled in.

## Added later on live, still demo data

- Three TEST conformity rules on TEST-DCP (temperature 70-85, P2O5 28-32, density 1.20-1.30),
  created for the tank-sample analytics. They live in `factory_conformity_rules` and go with the
  rest of the demo data at cleanup.

## The store writes the delivery, security only reports it (raw_materials migrations 0014 and 0015)

The flow changed: general security only reports that a truck arrived and roughly what it carries;
the store receives it and writes the supplier, vehicle, declared weight, the material's form and the
packing; then the lab samples it, Quality Control decides, the weighbridge weighs it, and the store
receives it a second time and adds it to stock.

What that changed on live, none of it demo data:

| What | Where | State |
|---|---|---|
| `raw_material_deliveries.supplier` | now nullable (migration 0014) | existing rows keep their supplier |
| `raw_material_deliveries.vehicle_number` | now allows an empty value | existing rows keep theirs |
| `raw_material_deliveries.weight_tons` | now nullable | existing rows keep their weight |
| `raw_material_deliveries.material_form` | new column, the material's form (مطحون / مجروش ...) | empty on every existing row; nobody recorded it before |
| `raw_material_deliveries.packing` | new column, the packing (بجزات، سايب ...) | empty on every existing row |
| `raw_material_deliveries.status` | new value `written` (كتبها المخزن) between `arrived` and `sampled` | migration 0015 backfills every row that was `arrived` to `written`, because each of them already carried a supplier and a vehicle - so no row falls back to waiting for the store |
| `material_forms` | new table (migration 0014) | created empty. The store picks the form from this list, per material, maintained in raw materials settings. Add the real forms for each material there |

The four live demo deliveries were all `decided` before this change and stay `decided`; their
supplier, vehicle and weight are untouched. The backfill only moves rows that were still `arrived`.

## Material forms and packing types (raw_materials migrations 0016 and 0017)

Both are reference lists the storekeeper maintains from raw materials settings, not demo data.

| What | Where | State |
|---|---|---|
| `packing_types` | new table (migration 0016) | created empty. He adds the packing types from الإعدادات › أشكال الخامات والتعبئة |
| `material_forms` rows for phosphate | migration 0017 | adds مطحون and مجروش to the real phosphate material only (material name contains فوسفات and the code does not start with TEST). No other material gets a form: nothing is invented for materials he has not named forms for |

The settings screen is `الإعدادات › أشكال الخامات والتعبئة` (`/warehousing/raw-materials/settings/forms/`): add, rename and remove a form per material, and add, rename and remove packing types. Nothing there needs a deploy.

One more note on the phosphate forms: on live the only phosphate material that exists is the demo
`حجر فوسفات (TEST)`, because the real materials have not been entered yet. Migration 0018 therefore
seeds مطحون and مجروش on that demo material so the store's pick list is not empty. Those two rows are
demo data and go with the rest at cleanup; when the real phosphate material is created, add its forms
from الإعدادات › أشكال الخامات والتعبئة.

## The three seeded departments were deleted on request (plants migration 0009)

Abdoo asked for them to be removed. They came from the app's own seed, `plants/0002_phase_and_org_updates.py`
(QC_ECOPHOS / QC ECOPHOS, QC_SOP / QC SOP, EXEC / Executive Office), not from anything he typed.

| What | Where | State |
|---|---|---|
| the three seeded departments | `departments` | deleted by `plants/0009_remove_seeded_departments`, which runs on every deploy and is idempotent, so a later deploy cannot put them back |
| positions attached to them | `org_positions` | deleted by the same migration (live had none; a fresh database would have had six on Executive Office) |
| department scopes | `department_plant_scope`, `org_position_department_scope` | deleted by the same migration (live had none) |
| the six executive roles (CEO, Deputy CEO, Head of Quality Sector, Head of ECOPHOS / SOP / SA Production Sector) | `roles` | kept. Same migration created them, but nobody has asked to remove them; they are not departments and nothing points at them |

Verified on live after the deploy: the three rows are gone from `departments`, the eight foreign keys that
point at `departments` are still empty, and the raw materials, production and admin screens still load.

## Demo reference data so the production walk works (factory migration 0033)

The production stages read each plant's own setup, and no plant had any. So that the walk can happen,
migration 0033 seeds reference data on **TEST-DCP only** (matched by plant name, case-insensitive;
nothing on a real plant):

| What | Rows on TEST-DCP |
|---|---|
| reaction stages | TEST-مرحلة التفاعل (order 1), TEST-مرحلة النضج (order 2) |
| reaction tests | Temperature (°C), P2O5 % (%), Density (g/cm3), all with the reaction scope |
| grades | TEST-G1 (primary) |
| packing types | TEST-شيكارة 50 |
| packing locations | TEST-صالة التعبئة |

All of it is demo data and goes at cleanup, together with the TEST-DCP plant, its tanks, its conformity
rules and the TEST raw materials. Nothing was seeded on any real plant, and the migration does nothing
if TEST-DCP is not there.

## The organisation tree (company → sector → department → section → person)

New tables, all data he maintains, seeded with nothing: `org_companies`, `org_sector_kinds`,
`org_sectors` (with `company_id`), `org_sections`, `org_job_titles`, `org_job_grades`,
`org_position_levels`, `org_position_plant_scope`. Columns added by SQL on the legacy tables:
`departments.sector_id`, `org_positions.section_id`, `org_positions.position_level_id`,
`plants.company_id`, `material_storages.company_id`.

The screen is `الهيكل التنظيمي` (`/org/structure/`, also in the sidebar under المصانع): add a company,
then a sector inside it with its plants, then a department under the sector, a section under the
department, and a person in the section with his title, grade and level.

Tenancy: `Company` is a tenant, not a primary. A sector belongs to one company, a plant belongs to one
company, and the warehouse belongs to one company; everything else resolves up to one of those. The
scoped manager fails closed: with no company in context it returns no rows.

Nothing was created on live for him: the first company is his. A demo chain created for a screenshot
is TEST-* data and goes at cleanup.

## شعار الشركة (Branding) — 2026-12-20

- **مفيش صفوف قاعدة بيانات** اتضافت للبراندنج. الأصول الرسمية لشركة ايفرجرو مرفقة مع الكود في
  `backend/static/branding/evergrow/` (SVG عريض، PNG شفاف 4000px، نسخة بيضاء، العلامة، الأيقونة،
  وأيقونات 32/180/192/512). مفيش نسخ في قاعدة البيانات ولا في وسائط، فمفيش حاجة تتشال عند التنظيف.
- الهيدر والمطبوعات بيقروا `Company.logo_wide`، والدخول والأيقونة بيقروا `Company.logo_mark`
  (الاتنين FileField فاضيين افتراضيًا، ورفعهم من شاشة الهيكل التنظيمي ← بطاقة «شعار الشركة»).
- لو الشركة اسمها أو كودها فيه `evergrow` / `ايفرجرو`، أو لسه مفيش شركة مسجّلة، النظام بيستخدم
  الأصول المرفقة مع الكود. أي شركة تانية من غير شعار مرفوع بيظهر اسمها لوحده.
- الملفات المرفوعة بتتخزن في `backend/media/company_logos/` (متجاهَل في git). على Render القرص مؤقت،
  فالشعار المرفوع بيضيع مع كل نشر؛ الأصول المرفقة مع الكود هي اللي بتفضل.
- إذن الاستلام المطبوع: `/warehousing/raw-materials/data/delivery/<id>/note/` — كود النموذج EV-WH-F-01،
  Rev. 00. نموذج ايفرجرو EV-QC-P-10-F-31 هو المرجع لشكل الرأس/التذييل فقط، والنموذج نفسه مش مبني.

## بيانات تجريبية على الموقع المباشر — 2026-12-20 (شاشة وصول الشاحنة)

اتضافت عشان نتأكد إن قوائم الإعدادات بتنزل في شاشات المخزن فورًا، وكلها باسم TEST-* وبتتشال وقت التنظيف:

- نوع تعبئة: **بجزات (TEST)** — من إعدادات المخازن › أشكال الخامات والتعبئة › أنواع التعبئة.
- شكل خامة: **مجروش (TEST)** لخامة حجر جيري (TEST) — من نفس الشاشة › أشكال كل خامة.
- شحنة واصلة: **رقم 6** (حجر جيري TEST، بدون رقم سيارة، اسم السائق «سائق تجريبي TEST»)
  — من شاشة تسجيل وصول شاحنة، عشان نتأكد إن اسم السائق بيوصل للمخزن.

مفيش أي صفوف حقيقية اتلمست، ومفيش أي حذف.

## باتشات الجودة وتخصيصها للطلبيات — 2026-12-20

كل اللي تحت بيانات TEST-* اتعملت على الموقع المباشر عشان نختبر المسار كامل من الاستلام لحد التخصيص،
وبتتشال وقت التنظيف:

- تعريفات على مصنع TEST-DCP: مرحلة تفاعل «TEST - تفاعل»، درجة «TEST»، نوع تعبئة «بجزات (TEST)».
- درجة جودة مشتركة: الكود `local` (وصفها «TEST - درجة محلية») — تعريف مشترك، مش مربوط بمصنع.
- منتج نهائي: `TEST-P1` — «منتج تجريبي TEST».
- دفعة إنتاج على TEST-DCP: حجر فوسفات (TEST) 12.500 طن، اتعملها استلام + قراءة تفاعل + منتج نهائي
  (طن C1(1)، درجة TEST-G1) + تعبئة «بجزات (TEST)» → اتعبأت.
- دفعة إنتاج على **Dcp** (مصنع حقيقي) اتعملت بالغلط أثناء التجربة: حجر جيري (TEST) 10.000 طن،
  حالتها «في انتظار قراءة التفاعل» — مفيش عليها أي قراءة ولا منتج. تتشال وقت التنظيف.
- باتش جودة: `QB-25-00002` على TEST-DCP، 12.500 طن، معتمد، متخصّص منه 10.000.
- طلبية بيع: `TEST-SO-1` (عميل تجريبي TEST، 10 طن) + تخصيص 10.000 طن من الباتش.

مفيش أي صفوف حقيقية اتلمست، ومفيش أي حذف.

## شهادة التحليل وتقارير عدم المطابقة — 2026-12-20

- شهادة تحليل: **EV-QC-COA-01** على الباتش `QB-25-00002` — بتطبع من شاشة باتشات الجودة (زرار «شهادة تحليل»)،
  وفيها اللوط ونتائج عينته والطلبيات المتخصّصة منه.
- تقرير عدم مطابقة: **NCR-2026-001** على الباتش `QB-25-00002` — 2.500 طن، تصرف مقترح «رفض»،
  السبب الجذري «تخزين مكشوف (TEST)». لسه مفتوح، ويتقفل بقرار وإجراء مكتوب.

مفيش أي صفوف حقيقية اتلمست، ومفيش أي حذف.

## إشعارات المراحل — مستخدمون تجريبيون — 2026-12-20

- حسابان تجريبيان على الموقع المباشر: `test_store` (مجموعة «الاستلام والتخزين») و`test_lab` (مجموعة «المعمل»).
  الغرض: إثبات إن كل واحد بيشوف إشعارات مرحلته بس. يتشالوا وقت التنظيف.
- شحنة وصول تجريبية من شاشة الأمن العام: حجر جيري (TEST)، السائق «سائق تجريبي TEST» — لسه في انتظار الاستلام.

## شاشة التحميل — 2026-12-20

- شحنة خارجة تجريبية: طلبية `TEST-SO-1` ← باتش `QB-25-00002` ← مصنع TEST-DCP، شاحنة `TEST-TRK-LD1`،
  السائق «سائق تحميل TEST»، الوزن المخطط 10.000 طن، حالتها «جاهزة للتحميل». لسه ما اتحمّلتش ولا اتقفلت.

## التحميل والوردية — 2026-12-20 (تحديث)

- الشحنة التجريبية اتحمّلت واتقفلت: وزن ميزان 10.400 طن مقابل مخطط 10.000 (4%، السماحية 0.50%)،
  السيل `SEAL-LD-0001`، واعتماد فرق الوزن مكتوب عليه «TEST - فرق وزن معتمد من مسؤول التحميل»،
  وصدر إذن التحميل `EV-WH-LD-01 #1`. **مطلوب عدم حذف أي بيانات — الصفوف دي بتفضل مكانها.**
- صرف تجريبي 3.000 طن حجر جيري (TEST) من TEST-مخزن الجير إلى TEST-DCP، واتستلم في المصنع
  بوردية «أولى» وفتح لوط إنتاج جديد (في انتظار قراءة التفاعل) — لإثبات وردية اللوط.

## التحضير والمستندات — 2026-12-20

- شحنة تحضير تجريبية: `TEST-SO-1` ← `QB-25-00002` ← TEST-DCP، شاحنة `TEST-TRK-PREP`، 2.000 طن،
  اتحضّرت بـ40 عبوة مطلوبة و40 معدودة (مطابقة) — لإثبات بوابة التحضير قبل التحميل.
- الشحنة القديمة `TEST-TRK-LD1` (مقفولة) ظاهرة في شاشة المستندات بمستنداتها الثلاثة.

## طلبيات التصدير — 2026-12-20

- طلبية تصدير تجريبية: `TEST-XP-1` — «عميل تصدير TEST»، جهة الوصول «ميناء الإسكندرية (TEST)»، 25.000 طن،
  الحالة «مؤكدة». اتثبتت على الموقع المباشر من شاشة طلبيات التصدير.

## قواعد سحب العينات — 2026-12-20

- على TEST-DCP: نوع التعبئة «TEST-شيكارة 50» ← العينة الواحدة من 25 وحدة، و«بجزات (TEST)» ← من 5 وحدات.
  (القيم الافتراضية كانت 1 لكل نوع.)
- عينة مسجّلة: `SMP-00002-001` على اللوط 2 (حجر فوسفات TEST 12.500 طن)، نوع التعبئة «بجزات (TEST)»،
  سُحبت من 4 وحدات — لسه ما اتحللتش.

## شيت العينة — 2026-12-20

- العينة `SMP-00002-001` اتسجلت نتائجها على الموقع المباشر: Density 1.150، P2O5 % 28.500، Temperature 32.000
  — كلها «داخل الحدود» لأن قواعد المطابقة لسه ما اتعملتش لحدود لكل اختبار، وحالة العينة بقت «Results Entered».

## قرار الجودة — 2026-12-20

- العينة `SMP-00002-001` اتخذ عليها قرار **Conform** من شاشة قرارات الجودة، والسبب «TEST - مطابق لمواصفة العميل»،
  والقرار مسجّل باسم abdoo. (جرّبت محليًا كمان رفض/حجز من غير سبب → مرفوض، وبسبب → بيتسجل.)

## Loading screen test rows (2026-12-21)
- Shipment id 3 created from TEST allocation (TEST-SO-1 / QB-25-00002) while testing the new loading panel — delete with the other TEST rows.
- Shipment id 2 (TEST-TRK-PREP) was loaded through the panel: actual 2.010 t, seal SEAL-TEST-UI, status اتحمّلت — في انتظار القفل.

# طرح دیتابیس

همه‌ی جدول‌ها پیشوند `buildings_` دارند. سازگار با SQLite (توسعه) و PostgreSQL (production؛ `DATABASE_URL`).

## Migrationها
| نسخه | محتوا | برگشت‌پذیر |
|---|---|---|
| `0001_initial` | نسخه‌ی اولیه | — |
| `0002_notice_board` | سنجاق/ویرایش اعلان، `notices_seen_at` | بله |
| `0003_platform_domain` | ساختار کامل جدید (فقط افزودن ستون/جدول؛ حذف `unique_together(unit, period, title)` روی شارژ و جایگزینی با یکتایی `(unit, batch)`) | بله |
| `0004_migrate_legacy_data` | انتقال داده (پایین) | بله (وضعیت درخواست‌ها برمی‌گردد) |

`0004` در تست خودکار (`tests/test_migrations.py`) روی داده‌ی نسخه‌ی قبل اجرا، بررسی و برگردانده شده و روی دیتابیس واقعی فایل rar هم بدون خطا اجرا شد.

**انتقال‌ها**: Profile(resident) → Membership(owner/tenant) · Profile(guard) → Membership(guard) · کاربران staff غیر superuser → Membership(manager) در همه‌ی ساختمان‌ها (حفظ رفتار قبلی) · مالک/مستأجر روی واحد → Occupancy · شارژهای قبلی → ChargeBatch(legacy) · وضعیت درخواست open/doing/done → new/in_progress/resolved · شماره رسید `R0000001` · notices_seen_at → NoticeRead. **هیچ ستونی حذف نشده**؛ `Profile.role/unit/building` فقط برای سازگاری مانده است.

## جدول‌ها

### هسته
| جدول | فیلدهای کلیدی | نکته |
|---|---|---|
| `organization` | name, is_active | |
| `organizationmember` | org, user | یکتا (org, user) |
| `building` | name, fixed_charge, charge_per_m2, due_day, transparency, organization, is_active, plan, subscription_until | حذف نمی‌شود (تعلیق) |
| `unit` | building, number, block, floor, area, coefficient, charge_override, opening_balance, resident_count, parking, storage, occupancy, is_active | یکتا (building, number) |
| `occupancy` | unit, kind(owner/tenant), name, phone, start_date, end_date, user | تاریخچه‌ی سکونت |
| `membership` | user, building, role, unit, is_active, start_date, end_date | ایندکس (user, building, is_active) |
| `profile` | user, phone, fails, locked, must_change, notify_prefs(JSON) | |
| `invitation` | building, role, unit, token(یکتا), expires_at, accepted_*, revoked | یک‌بارمصرف |
| `usersession` | user, session_key, ip, user_agent, last_seen | |
| `passwordresetcode` | user, code_hash, expires_at, attempts, used_at | کد هش‌شده |
| `facility`, `buildingcontact`, `buildingdocument` | building, … | |

### مالی (مبلغ‌ها: تومان، BigInteger)
| جدول | فیلدهای کلیدی | نکته |
|---|---|---|
| `chargebatch` | building, period, category, title, method, params(JSON), total, due_date, status(draft/issued/void), override_reason, legacy | ایندکس (building, period, category, status) |
| `charge` | unit(PROTECT), batch(PROTECT), period, title, category, amount(±), due_date, is_void + void_* | یکتا (unit, batch) |
| `payment` | unit(PROTECT), kind(payment/refund), amount, date, method, reference, receipt_no, idem_key(یکتا), is_void + void_* | |
| `paymentintent` | unit, user, amount, provider, status, authority, ref_id, sandbox_approved, payment(1:1), verified_at | یکتا (provider, authority) |
| `expense` | building(PROTECT), category, amount, date, vendor, invoice, status(approved/pending/rejected), is_void + void_* | |
| `pendingpayment` | — | قدیمی، فقط نگهداری داده |

### ارتباطات و سیستم
| جدول | فیلدهای کلیدی |
|---|---|
| `notice` | building, title, text, pinned, status, audience, publish_at, expires_at, attachment |
| `noticeread` | notice, user (یکتا) |
| `ticket` | building, unit, title, category, priority, status, assignee, created_by, updated |
| `ticketevent` | ticket, actor, kind, old/new_status, text, internal |
| `ticketimage` | ticket, file |
| `visit` | building, unit, name, kind, note, arrived, left, created_by, closed_by |
| `auditlog` | building, actor, action, target_type/id, summary, data(JSON بدون اسرار), ip, created |
| `notification` | user, building, kind, title, body, url, read_at, dedupe_key(یکتا) |

## قواعد یکپارچگی
- رکورد مالی حذف نمی‌شود (PROTECT + ادمین فقط‌خواندنی)؛ اصلاح = ابطال با دلیل یا اصلاحیه.
- تراز همیشه از دفتر محاسبه می‌شود و ذخیره نمی‌شود (منبع واحد حقیقت).
- عملیات حساس داخل `transaction.atomic` با `select_for_update` (صدور، ابطال، تأیید پرداخت آنلاین).

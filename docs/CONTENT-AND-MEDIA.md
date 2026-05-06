# Контент: локали, медиа, редактор

## 1. Сущности на двух локалях (ru / en)

**Текущее состояние:** блог и новости в `web/src/lib/content/blog.ts` — у каждой записи поле `locale: "ru" | "en"`, свой `slug`; выборка через `getBlogPost(slug, locale)` и `getBlogListForLocale(locale)`.

**Целевая модель API (черновик):**

| Поле | Назначение |
|------|------------|
| `id` | UUID |
| `slug` | Уникален в паре с `locale` (или глобально — на выбор продукта) |
| `locale` | `ru` \| `en` |
| `title`, `excerpt`, `body_html` | Локализованный контент |
| `status` | `draft` \| `published` |
| `published_at` | nullable |
| `cover_asset_id` | FK на медиа (опционально) |

Переводы связки: либо общий `translation_group_id`, либо явные ссылки `locale_ru_id` / `locale_en_id`. Фронт уже использует префикс локали в URL (`next-intl`).

## 2. Загрузка изображений и фронт

- **Сейчас:** `POST /api/upload` (Next.js) принимает `multipart/form-data` с полем `file`, проверяет cookie админки `wc-admin`, пишет файл в `public/uploads/<uuid>.<ext>`, ответ `{ url: "/uploads/..." }`.
- **Фронт:** вставка в TipTap через `setImage({ src: url })`; на сайте картинки отдаются как статика из `/uploads/...`.
- **Прод:** вынести хранилище в S3/объектное хранилище, подписанные URL, ограничение MIME/размера, антивирус/опционально CDN; публичный Next остаётся прокси или только presigned upload.

## 3. Редактор (админка)

- **Стек:** TipTap — StarterKit (заголовки H2/H3, списки, цитата, код, блок кода, HR), Link, Underline, Strike, Image, TextAlign, Placeholder.
- **Сохранение:** кнопка «Черновик» сейчас только уведомление; персистентность — через будущий `POST /api/content/...` с HTML или JSON TipTap.

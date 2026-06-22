# I18N Policy

## Policy objective

Dam bao ung dung co nen song ngu ro rang, co the mo rong, va khong tao debt tu hardcoded UI text.

## Supported locales

- `vi`
- `en`

## MVP requirements

- Frontend su dung `react-i18next`
- Co locale switcher VI/EN
- User co the luu locale preference
- Shell UI khong duoc hardcode visible text
- Backend tra `message_key` trong error shape de frontend tu dich

## Translation boundaries

### Frontend

- Page titles
- Buttons, labels, helper text
- Empty states
- Validation messages hien thi
- Notification UI text

### Backend

- `error_code`
- `message_key`
- optional interpolation params

Backend khong can tra string da dich.

## Content that stays unlocalized

- Database names
- API names
- internal enum keys
- log/event identifiers

## Implementation rules

- Dung message keys co namespace ro rang, vi du: `auth.login.title`, `post.publish.preview_required`
- Khong dung text visible hardcoded trong layout shell
- Form validation can bind voi key, khong nhung string raw vao component
- Neu du lieu nguoi dung la content tu do, khong dich

## Accessibility and QA

- Smoke check ca hai locale sau moi phase UI chinh
- Kiem tra text khong bi vo layout o mobile-first shell
- Bao dam feed/chat/form van dung khi doi locale

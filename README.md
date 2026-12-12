# ytbot — GAMOV Shop uchun bepul YouTube avtopilot

Har kuni o'zi ishlaydi (GitHub Actions, bepul):

| Vaqt (Toshkent) | Ish |
|---|---|
| 21:17 | Short #1 |
| 00:43 | Long (top-list) #1 |
| 03:11 | Short #2 |
| 05:37 | Long #2 |
| 07:23 | Short #3 |
| 09:05 | Tahlil + Telegram hisobot |

Vaqtlar AQSh tomoshabinlari faol bo'lgan soatlarga mos (11:00–21:30 ET).

## Nima qiladi

1. **Mahsulot oladi** — gamov.shop va merrylittlehome do'konlarining ochiq katalogidan, faqat sotuvdagi (stock'dagi) mahsulotlarni. Qurol va diniy mahsulotlar chiqarib tashlanadi. Bir mahsulot 45 kun ichida qayta joylanmaydi.
2. **Ssenariy yozadi** — mahsulotning o'z ma'lumotidan (soxta sharh, soxta "oxirgi 3 ta qoldi" yo'q). `GEMINI_API_KEY` qo'yilsa, Google Gemini (bepul) bilan yozadi; bo'lmasa, turli shablonlar bilan.
3. **Ovoz** — Microsoft Edge neural ovozlari (edge-tts, bepul), 4 xil ovoz almashib turadi.
4. **Video** — mahsulot rasmlari harakatda (zoom), katta subtitrlar (har so'z belgilanadi), narx, do'kon nomi. Short: 1080×1920, ~20–45 s. Long: 1920×1080, 8 ta mahsulot, ~4 daqiqa, bo'limlar (chapters) bilan.
5. **Sarlavha + oblojka (thumbnail)** — 6 xil sarlavha uslubi, analytics qaysi biri ko'proq ko'rilsa, shuni ko'proq ishlatadi.
6. **Joylaydi** — YouTube Data API orqali, tavsifda mahsulot havolasi (UTM bilan, Shopify Analytics'da YouTube'dan kelgan sotuvni ko'rasiz).
7. **O'rganadi** — har kuni YouTube Analytics'dan: qaysi kategoriya, qaysi do'kon, qaysi sarlavha uslubi ko'proq ko'rilyapti; Short uzunligini tomosha foiziga qarab o'zgartiradi; muammolarni topadi (bloklangan, rad etilgan, 0 ko'rishli videolar).
8. **Hisobot** — Telegram'ga: obunachilar, 7 kunlik ko'rishlar, soatlar, bugungi videolar, eng yaxshi videolar va "e'tibor kerak" bo'limi.

## O'rnatish (bir marta, ~20 daqiqa)

### 1. GitHub
- github.com'da bepul akkaunt, yangi **public** repo (public repo uchun Actions daqiqalari cheksiz bepul).
- Shu papkadagi hamma faylni repo'ga yuklang.

### 2. Google Cloud (YouTube API)
1. https://console.cloud.google.com → yangi project: `ytbot`.
2. APIs & Services → Library → **YouTube Data API v3** va **YouTube Analytics API** ni Enable qiling.
3. OAuth consent screen → External → app nomi `GAMOV Shop uploader`, o'z email'ingiz → Test users'ga GAMOV Shop kanali egasi bo'lgan Gmail'ni qo'shing → **Publish app** (aks holda token 7 kunda eskiradi).
4. Credentials → Create credentials → OAuth client ID → **Desktop app** → JSON'ni yuklab oling, `scripts/client_secret.json` deb saqlang.
5. Kompyuteringizda: `pip install google-auth-oauthlib` → `python scripts/get_refresh_token.py` → GAMOV Shop kanalini tanlang. Chiqqan 3 ta qiymatni yozib oling.

### 3. ⚠️ YouTube API audit (muhim)
Google qoidasi: 2020-yildan keyin yaratilgan, tekshiruvdan o'tmagan API project orqali yuklangan videolar **avtomatik "private" bo'lib qoladi**. Public bo'lishi uchun bepul audit formasini to'ldiring:
https://support.google.com/youtube/contact/yt_api_form
("I want to have my API project audited" → foydalanish: o'z kanalimga o'z do'konim mahsulot videolarini yuklash). Javob odatda bir necha hafta oladi. Audit o'tguncha bot ishlayveradi, videolar private yig'iladi, hisobotda ogohlantirish chiqadi.

### 4. Telegram hisobot
- Telegram'da @BotFather → /newbot → token.
- Botga /start yozing, keyin `https://api.telegram.org/bot<TOKEN>/getUpdates` ochib `chat.id` ni oling.

### 5. GitHub Secrets
Repo → Settings → Secrets and variables → Actions → New repository secret:

| Nomi | Qiymat |
|---|---|
| `YT_CLIENT_ID` | 2-qadamdan |
| `YT_CLIENT_SECRET` | 2-qadamdan |
| `YT_REFRESH_TOKEN` | 2-qadamdan |
| `TELEGRAM_BOT_TOKEN` | 4-qadamdan |
| `TELEGRAM_CHAT_ID` | 4-qadamdan |
| `GEMINI_API_KEY` | ixtiyoriy, https://aistudio.google.com/apikey (bepul) |

### 6. Sinov
Repo → Actions → ytbot → Run workflow → `short`. 3–5 daqiqada video kanalda paydo bo'ladi va Telegram'ga xabar keladi.

## Sozlash
`config.json`:
- `stores` — do'konlar ro'yxati (yangi do'kon qo'shish mumkin)
- `exclude_title_words` — hech qachon joylanmaydigan so'zlar
- `voices_rotation` — ovozlar
- `privacy` — `public` / `unlisted` / `private`
- `exploration` — 0.3 = videolarning 30% yangi kategoriya/uslubni sinaydi

## Oflayn test
```
pip install -r requirements.txt
python main.py test
```
`out/` papkasida namuna Short va long video chiqadi (internet va upload kerak emas).

## Kreditlar
G'oya va pipeline tuzilishi: [harry0703/MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) (MIT). Shriftlar: Anton, DM Sans (SIL Open Font License).

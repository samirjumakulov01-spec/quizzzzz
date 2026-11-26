# IMTIHON — serverga deploy qilish qo'llanmasi

Bu qo'llanma Ubuntu 22.04/24.04 VPS uchun yozilgan (kamida 2 GB RAM, 2 CPU, 20 GB disk).
Asosiy yo'l — **Docker**. Docker'siz variant oxirida (7-bo'lim).

```
Internet ──HTTPS──> Host Nginx (certbot SSL) ──> 127.0.0.1:8080  web (Nginx + React build)
                                                                    ├─ /api, /ws, /static, admin ──> backend (Daphne)
                                                                    └─ /media  (rasmlar)
                                  backend, worker, beat ──> PostgreSQL, Redis   (faqat ichki tarmoq)
```

---

## 0. Serverga yuborishdan OLDIN (o'z kompyuteringizda)

1. **Frontend'ni build qilib ko'ring** — u hali bir marta ham kompilyatsiya qilinmagan:
   ```powershell
   cd imtihon\frontend
   npm install
   npm run build
   npm test
   ```
   Xato chiqsa, tuzatmasdan deploy qilmang (Docker build ham xuddi shu joyda to'xtaydi).
   `npm install` yaratgan **`package-lock.json` faylini loyihada qoldiring** — server aynan shu versiyalarni o'rnatadi.
2. Kodni **Git** orqali yuboring (tavsiya). `.gitignore` quyidagilarni avtomatik chiqarib tashlaydi:
   `.venv/`, `node_modules/`, `.env`, `db.sqlite3`, `logs/`, `media/`.
   Zip qilsangiz, bularni **qo'lda olib tashlang**. Ayniqsa `backend/.env` ichidagi eski
   `DJANGO_SECRET_KEY` serverda ishlatilmasin.

## 1. Serverni tayyorlash (bir marta)

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git nginx certbot python3-certbot-nginx ufw curl
# Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER   # keyin qayta login qiling

# Firewall: faqat SSH, HTTP, HTTPS
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
```

DNS: domeningizning `A` yozuvi (va `www`) server IP manziliga qaratilgan bo'lsin.

## 2. Kodni joylash va `.env`

```bash
sudo mkdir -p /srv/imtihon && sudo chown $USER /srv/imtihon
git clone <repo-url> /srv/imtihon
cd /srv/imtihon
cp backend/.env.production.example backend/.env
nano backend/.env
chmod 600 backend/.env
```

`.env` da albatta to'ldiring:

| O'zgaruvchi | Qiymat |
|---|---|
| `DJANGO_SECRET_KEY` | `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DJANGO_ALLOWED_HOSTS` | `sizning-domen.uz,www.sizning-domen.uz` |
| `DJANGO_ADMIN_URL` | taxmin qilib bo'lmaydigan yo'l, masalan `boshqaruv-7f3k2/` |
| `FRONTEND_URL`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | `https://sizning-domen.uz` |
| `POSTGRES_PASSWORD` | `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `EMAIL_*` | SMTP ma'lumotlari (parolni tiklash xatlari uchun) |
| `AI_PROVIDER`, `AI_API_KEY` | ixtiyoriy |

`DJANGO_DEBUG=False` bo'lishi shart (`deploy.sh` buni tekshiradi).

## 3. Ishga tushirish

```bash
chmod +x deploy/*.sh
./deploy/deploy.sh
```

Skript nima qiladi:
- `.env` ni tekshiradi (DEBUG, kalit uzunligi, DB paroli);
- image'larni build qiladi;
- PostgreSQL, Redis, backend, worker, beat va web'ni ishga tushiradi;
- migratsiyalarni bajaradi, kategoriya va yutuqlarni yaratadi;
- `manage.py check --deploy` ni o'tkazadi;
- `/api/health/` sog'lomligini kutadi.

Administrator yarating (bir marta):

```bash
docker compose -f docker-compose.prod.yml --env-file backend/.env exec backend python manage.py createsuperuser
```

> Productionda `seed_demo --with-users` ishlatmang — u demo akkauntlar yaratadi.

## 4. Domen va HTTPS

```bash
sudo cp deploy/nginx/imtihon-host.conf /etc/nginx/sites-available/imtihon
sudo sed -i 's/imtihon.example.uz/sizning-domen.uz/g' /etc/nginx/sites-available/imtihon
sudo ln -s /etc/nginx/sites-available/imtihon /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d sizning-domen.uz -d www.sizning-domen.uz --redirect
```

Certbot sertifikatni o'zi yangilab turadi (`systemctl list-timers | grep certbot`).

Tekshiring:
- `https://sizning-domen.uz` — sayt ochiladi;
- `https://sizning-domen.uz/api/health/` → `{"status":"ok","database":"postgresql","redis_configured":true,...}`;
- multiplayer xona yarating va ikkinchi brauzerdan qo'shiling (WebSocket ishlashini tekshirish);
- parolni tiklash xati keladimi (SMTP).

HTTPS bir necha kun muammosiz ishlagach, `.env` da `SECURE_HSTS_SECONDS=31536000` qilib, `./deploy/deploy.sh` ni qayta ishga tushiring.

## 5. Backup

```bash
sudo mkdir -p /var/backups/imtihon && sudo chown $USER /var/backups/imtihon
crontab -e
# qo'shing:
15 3 * * * /srv/imtihon/deploy/backup.sh >> /var/log/imtihon-backup.log 2>&1
```

Har kecha PostgreSQL dump va `media/` arxivi saqlanadi (14 kun). **Nusxalarni boshqa joyga ham ko'chiring** (rclone, S3, boshqa server) — server o'zi buzilsa, undagi backup ham yo'qoladi.
Tiklash buyrug'i `deploy/backup.sh` oxirida yozilgan. Bir marta tiklashni sinab ko'ring.

## 6. Kundalik ishlar

```bash
cd /srv/imtihon
git pull && ./deploy/deploy.sh                                   # yangi versiya
docker compose -f docker-compose.prod.yml --env-file backend/.env ps          # holat
docker compose -f docker-compose.prod.yml --env-file backend/.env logs -f backend   # loglar
docker compose -f docker-compose.prod.yml --env-file backend/.env restart backend
```

Monitoring: `https://sizning-domen.uz/api/health/` ni UptimeRobot yoki shunga o'xshash xizmatga qo'shing.

## 7. Docker'siz variant (ixtiyoriy)

`deploy/systemd/` (Daphne, Celery worker, Celery beat) va `deploy/nginx/imtihon-bare-metal.conf` fayllari shu holat uchun:

```bash
sudo apt install -y postgresql redis-server python3-venv nginx
sudo adduser --system --group imtihon
cd /srv/imtihon/backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# .env: POSTGRES_HOST=localhost, REDIS_URL=redis://localhost:6379/0, NUM_PROXIES=1
.venv/bin/python manage.py migrate && .venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py seed_demo && .venv/bin/python manage.py createsuperuser
cd ../frontend && npm ci && npm run build
sudo cp ../deploy/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now imtihon-daphne imtihon-celery imtihon-celerybeat
```

Nginx konfiguratsiyasidagi admin yo'li (`/boshqaruv-7f3k2/`) `.env` dagi `DJANGO_ADMIN_URL` bilan bir xil bo'lishi kerak.

## 8. Xavfsizlik ro'yxati (yakuniy tekshiruv)

- [ ] `DJANGO_DEBUG=False`, yangi `DJANGO_SECRET_KEY`, kuchli `POSTGRES_PASSWORD`
- [ ] `backend/.env` huquqi `600`, Git'da yo'q
- [ ] HTTPS ishlayapti, HTTP → HTTPS redirect
- [ ] Faqat 22/80/443 portlar ochiq (`sudo ufw status`); 8000/5432/6379 tashqaridan yopiq
- [ ] Admin yo'li o'zgartirilgan, superuser paroli kuchli
- [ ] SMTP sozlangan, parolni tiklash xati keladi
- [ ] Backup cron ishlayapti va bir marta tiklab ko'rilgan
- [ ] SSH: parol bilan kirish o'chirilgan, faqat kalit (`PasswordAuthentication no`)
- [ ] `docker compose ... exec backend python manage.py check --deploy` — ERROR yo'q

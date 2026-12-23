# Архив соцсетей (GitHub-only)

Мониторинг публичных профилей через GitHub Actions, архив в репозитории, dashboard на GitHub Pages.

Статус реализации (этап 1):
- Готово и проверено автотестами на подставных данных: ядро (архив, дедупликация SHA-256, история, удаления, паузы при CAPTCHA/429), управление профилями через Issue Form.
- Адаптеры: Telegram (t.me/s) и VK (API) написаны, но НЕ проверены на живых данных. Instagram, TikTok, Locket — заглушки (этап 2).
- Dashboard: проверен в браузере на тестовых данных.

Секреты (Settings → Secrets and variables → Actions): GH_PAT (по желанию), VK_SERVICE_KEY (для VK).

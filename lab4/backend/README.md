# Python-бэкенд RAG

Из каталога `lab4` можно запустить бэкенд и инфраструктуру отдельно от фронтенда.

```bash
docker compose up --build backend pgadmin
```

При первом запуске Ollama загружает модели `bge-m3` и `qwen2.5:1.5b`. После загрузки FastAPI доступен на [localhost:8000/docs](http://localhost:8000/docs).

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/api/auth/register` | Регистрация по JSON с полями `username` и `password` |
| POST | `/api/auth/login` | Вход с теми же полями, выдача access-токена и cookie |
| POST | `/api/auth/refresh` | Обновление пары токенов по cookie |
| POST | `/api/auth/logout` | Завершение сессии по cookie |
| GET | `/api/documents` | Список своих документов |
| POST | `/api/documents` | Индексация файла `.txt` или `.md` в UTF-8, поле формы `file` |
| DELETE | `/api/documents/{id}` | Удаление своего документа и его фрагментов |
| POST | `/api/ask` | Ответ по своим документам, JSON с полем `question` |

После входа вставьте значение `access_token` в диалог **Authorize** в Swagger. Для запросов к документам и вопросов оно передаётся как `Authorization: Bearer <token>`. Access-токен действует 15 минут. Refresh-токен хранится в HttpOnly-cookie до 7 дней и меняется при каждом обновлении.

Для проверки загрузите UTF-8 файл с текстом «Студенческая лаборатория „Маяк“ открывается в 10:30 по субботам», затем задайте вопрос «Во сколько открывается лаборатория „Маяк“ в субботу?». В ответе API передаёт текст и фрагменты, использованные как контекст.

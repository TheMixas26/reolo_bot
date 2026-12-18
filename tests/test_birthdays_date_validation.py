import asyncio
import types

from tests.support import isolated_project_imports


def test_add_birthday_valid_ddmm(monkeypatch):
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["add_birthday"]) 

        called = []

        async def fake_upsert(user_id, name, day, month, year, username=None):
            called.append({"user_id": user_id, "name": name, "day": day, "month": month, "year": year, "username": username})

        monkeypatch.setattr(service, "upsert_birthday", fake_upsert)

        context = types.SimpleNamespace(logger_factory=lambda *a, **k: types.SimpleNamespace(say=lambda *a, **k: None))

        result = asyncio.run(service.add_birthday(context, 123, "Test User", "01.02"))

        assert result is True
        assert len(called) == 1
        assert called[0]["day"] == 1
        assert called[0]["month"] == 2
        assert called[0]["year"] == 2000


def test_add_birthday_valid_ddmmyyyy(monkeypatch):
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["add_birthday"]) 

        called = []

        async def fake_upsert(user_id, name, day, month, year, username=None):
            called.append({"user_id": user_id, "name": name, "day": day, "month": month, "year": year, "username": username})

        monkeypatch.setattr(service, "upsert_birthday", fake_upsert)

        context = types.SimpleNamespace(logger_factory=lambda *a, **k: types.SimpleNamespace(say=lambda *a, **k: None))

        result = asyncio.run(service.add_birthday(context, 321, "Other", "05.11.1990"))

        assert result is True
        assert len(called) == 1
        assert called[0]["day"] == 5
        assert called[0]["month"] == 11
        assert called[0]["year"] == 1990


def test_add_birthday_invalid_date(monkeypatch):
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["add_birthday"]) 

        called = []

        async def fake_upsert(*args, **kwargs):
            called.append(True)

        monkeypatch.setattr(service, "upsert_birthday", fake_upsert)

        context = types.SimpleNamespace(logger_factory=lambda *a, **k: types.SimpleNamespace(say=lambda *a, **k: None))

        result = asyncio.run(service.add_birthday(context, 111, "Bad", "31.02"))

        assert result is False
        assert len(called) == 0


def test_add_birthday_invalid_string(monkeypatch):
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["add_birthday"]) 

        called = []

        async def fake_upsert(*args, **kwargs):
            called.append(True)

        monkeypatch.setattr(service, "upsert_birthday", fake_upsert)

        context = types.SimpleNamespace(logger_factory=lambda *a, **k: types.SimpleNamespace(say=lambda *a, **k: None))

        result = asyncio.run(service.add_birthday(context, 222, "BadStr", "abc"))

        assert result is False
        assert len(called) == 0


def test_birthday_contact_prefers_username():
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["birthday_contact"])

        assert service._birthday_contact({
            "user_id": 123,
            "username": "@test_user",
        }) == "@test_user"


def test_birthday_contact_falls_back_to_user_link():
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["birthday_contact"])

        assert service._birthday_contact({
            "user_id": 123,
            "username": None,
        }) == "tg://user?id=123"


def test_daily_birthday_list_contains_contact_and_write_request(monkeypatch):
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["format_birthdays_list"])

        async def fake_refresh(context, chat_id):
            return None

        async def fake_get_all():
            return [{
                "user_id": 123,
                "name": "Test User",
                "username": "test_user",
                "day": 1,
                "month": 2,
            }]

        monkeypatch.setattr(service, "refresh_user_names", fake_refresh)
        monkeypatch.setattr(service, "fetch_all_birthdays", fake_get_all)
        monkeypatch.setattr(service, "days_until_birthday", lambda day, month: 0)
        monkeypatch.setattr(service, "randint", lambda start, end: 2)

        context = types.SimpleNamespace(chat_mishas_den=-100123)
        text = asyncio.run(service.format_birthdays_list(context))

        assert "@test_user" in text
        assert "Напишите имениннику добрые слова" in text


def test_personal_birthday_alert_uses_username(monkeypatch):
    with isolated_project_imports():
        service = __import__("plugins.birthdays.service", fromlist=["personal_birthday_alert"])
        monkeypatch.setattr(
            service,
            "TEXT",
            lambda *keys, **kwargs: "Сегодня день рождения у {contacts}! Поздравьте именинника!",
        )

        text = service._build_personal_birthday_alert([{
            "user_id": 123,
            "name": "Test User",
            "username": "test_user",
        }])

        assert "@test_user" in text
        assert "Поздравьте именинника" in text

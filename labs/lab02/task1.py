"""Завдання 1: модель користувача, сеансу та облікового запису (ООП).

Класи: User, Admin(User), Session, AuditRecord (@dataclass), AuditLog
і UserAccount, що об'єднує їх композицією. Демонстрацію запускає
команда python -m labs.lab02.main demo; при імпорті модуля вона не
виконується.
"""

import hashlib
import hmac
import ipaddress
import os
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import FrozenInstanceError, dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

# Зберігання паролів: PBKDF2-HMAC-SHA256, 600 000 ітерацій (OWASP).
PBKDF2_HASH_NAME = "sha256"
PBKDF2_ITERATIONS = 600_000
SALT_SIZE = 16  # байтів, тобто 128 біт випадковості
MIN_PASSWORD_LENGTH = 8

SESSION_TIMEOUT_SEC = 900  # 15 хвилин без дій

# Дії журналу аудиту: з назви одразу видно результат події.
LOGIN_SUCCESS = "login_success"
LOGIN_FAILURE = "login_failure"
LOGOUT = "logout"
SESSION_EXPIRED = "session_expired"
SESSION_REVOKED = "session_revoked"

# Спрощений формат email із завдання: локальна частина 3-64 символи
# (латинська літера, далі літери, цифри або _), потім @ і доменне ім'я
# принаймні з однією крапкою.
EMAIL_PATTERN = re.compile(
    r"""
    [A-Za-z][A-Za-z0-9_]{2,63}   # локальна частина
    @
    [A-Za-z0-9-]+                # перша частина домену
    (?:\.[A-Za-z0-9-]+)+         # одна або кілька частин після крапки
    """,
    re.VERBOSE,
)

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    """Повернути поточний час UTC з часовим поясом."""
    return datetime.now(timezone.utc)


def normalize_ip(ip: str) -> str:
    """Перевірити IP-адресу модулем ipaddress (ValueError, якщо ні)."""
    return str(ipaddress.ip_address(ip))


class User:
    """Користувач системи; пароль зберігається лише як хеш PBKDF2."""

    def __init__(
        self,
        username: str,
        email: str,
        role: str = "user",
        active: bool = True,
        password: Optional[str] = None,
    ) -> None:
        """Створити користувача; заданий пароль одразу хешується."""
        if not isinstance(username, str) or not username:
            raise ValueError("Ім'я користувача має бути непорожнім рядком")
        self.username = username
        self.email = email  # формат перевіряє сетер властивості
        self.role = role
        self.active = active
        self.__password_hash: Optional[bytes] = None
        self.__password_salt: Optional[bytes] = None
        if password is not None:
            self.set_password(password)

    @property
    def email(self) -> str:
        """Email користувача (зберігаються лише перевірені значення)."""
        return self._email

    @email.setter
    def email(self, value: str) -> None:
        """Змінити email після перевірки формату регулярним виразом."""
        if not isinstance(value, str):
            raise TypeError("Email має бути рядком")
        if EMAIL_PATTERN.fullmatch(value) is None:
            raise ValueError(f"Некоректний email: {value!r}")
        self._email = value

    @staticmethod
    def _derive_key(password: str, salt: bytes) -> bytes:
        """Обчислити PBKDF2-HMAC-SHA256 від пароля із сіллю."""
        return hashlib.pbkdf2_hmac(
            PBKDF2_HASH_NAME,
            password.encode("utf-8"),
            salt,
            PBKDF2_ITERATIONS,
        )

    def set_password(self, password: str) -> None:
        """Зберегти пароль як хеш із новою випадковою сіллю."""
        if not isinstance(password, str):
            raise TypeError("Пароль має бути рядком")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValueError(
                f"Пароль має містити щонайменше {MIN_PASSWORD_LENGTH} символів"
            )
        salt = os.urandom(SALT_SIZE)
        self.__password_salt = salt
        self.__password_hash = self._derive_key(password, salt)

    def check_password(self, password: str) -> bool:
        """Перевірити пароль, порівнюючи хеші за сталий час."""
        if self.__password_hash is None or self.__password_salt is None:
            return False
        if not isinstance(password, str):
            return False
        candidate = self._derive_key(password, self.__password_salt)
        return hmac.compare_digest(candidate, self.__password_hash)

    def deactivate(self) -> None:
        """Деактивувати користувача: увійти він більше не зможе."""
        self.active = False

    def __str__(self) -> str:
        """Показати користувача без жодних даних про пароль."""
        status = "активний" if self.active else "деактивований"
        return f"{self.username} <{self.email}>, роль: {self.role}, {status}"

    def __repr__(self) -> str:
        """Показати користувача для налагодження (без хешу і солі)."""
        return (
            f"{type(self).__name__}(username={self.username!r}, "
            f"email={self.email!r}, role={self.role!r}, "
            f"active={self.active!r})"
        )


class Admin(User):
    """Адміністратор: це користувач (Is-A) із набором дозволів."""

    def __init__(
        self,
        username: str,
        email: str,
        permissions: Optional[Iterable[str]] = None,
        active: bool = True,
        password: Optional[str] = None,
    ) -> None:
        """Створити адміністратора з копією переданих дозволів."""
        super().__init__(
            username, email, role="admin", active=active, password=password
        )
        # Нова множина для кожного об'єкта. Типове значення set() у
        # сигнатурі створилося б один раз і було б спільним для всіх.
        self._permissions: set[str] = set()
        for permission in permissions or ():
            self.grant_permission(permission)

    @property
    def permissions(self) -> frozenset[str]:
        """Дозволи лише для читання; змінюються через grant і revoke."""
        return frozenset(self._permissions)

    def grant_permission(self, permission: str) -> None:
        """Надати дозвіл (непорожній рядок)."""
        if not isinstance(permission, str) or not permission.strip():
            raise ValueError("Дозвіл має бути непорожнім рядком")
        self._permissions.add(permission)

    def revoke_permission(self, permission: str) -> None:
        """Відкликати дозвіл; відсутній дозвіл - не помилка."""
        self._permissions.discard(permission)

    def has_permission(self, permission: str) -> bool:
        """Перевірити дозвіл; неактивний адміністратор прав не має."""
        return self.active and permission in self._permissions

    def __str__(self) -> str:
        """Показати адміністратора разом із його дозволами."""
        permissions = ", ".join(sorted(self._permissions)) or "немає"
        return f"{super().__str__()}, дозволи: {permissions}"


class Session:
    """Сеанс: IP, час входу та останньої активності (усе в UTC)."""

    def __init__(self, ip: str, clock: Clock = utc_now) -> None:
        """Відкрити сеанс для перевіреної IP-адреси."""
        self.ip = normalize_ip(ip)
        self._clock = clock
        self.login_time = clock()
        self.last_activity = self.login_time

    def touch(self) -> None:
        """Позначити активність: оновити last_activity."""
        self.last_activity = self._clock()

    def is_active(self, timeout_sec: int) -> bool:
        """Чи минуло менше timeout_sec секунд від останньої дії."""
        if isinstance(timeout_sec, bool) or not isinstance(timeout_sec, int):
            raise TypeError("timeout_sec має бути цілим числом")
        if timeout_sec <= 0:
            raise ValueError("timeout_sec має бути додатним")
        idle = self._clock() - self.last_activity
        return idle < timedelta(seconds=timeout_sec)

    def __str__(self) -> str:
        """Коротко описати сеанс."""
        return (
            f"IP {self.ip}, вхід {self.login_time:%H:%M:%S} UTC, "
            f"остання дія {self.last_activity:%H:%M:%S} UTC"
        )


class OffsetClock:
    """Годинник UTC зі зсувом: тайм-аут без реального очікування."""

    def __init__(self) -> None:
        """Почати без зсуву: час збігається з реальним."""
        self._offset = timedelta()

    def __call__(self) -> datetime:
        """Повернути поточний час UTC плюс накопичений зсув."""
        return utc_now() + self._offset

    def skip(self, seconds: int) -> None:
        """Перемотати годинник уперед на задану кількість секунд."""
        self._offset += timedelta(seconds=seconds)


@dataclass(frozen=True)
class AuditRecord:
    """Запис аудиту; frozen=True забороняє змінювати його."""

    timestamp: datetime
    username: str
    action: str
    details: str = ""

    def __str__(self) -> str:
        """Рядок журналу: час UTC, користувач, дія, деталі."""
        line = (
            f"{self.timestamp:%Y-%m-%d %H:%M:%S} UTC  "
            f"{self.username:<12} {self.action}"
        )
        return f"{line} ({self.details})" if self.details else line


class AuditLog:
    """Журнал аудиту: записи лише дописуються, змінити їх не можна."""

    def __init__(self, clock: Clock = utc_now) -> None:
        """Створити порожній журнал із власним джерелом часу."""
        self._records: list[AuditRecord] = []
        self._clock = clock

    def add_log(
        self, username: str, action: str, details: str = ""
    ) -> AuditRecord:
        """Додати подію; пароль сюди ніколи не передається."""
        record = AuditRecord(self._clock(), username, action, details)
        self._records.append(record)
        return record

    def show_all(self) -> None:
        """Вивести всі записи журналу по порядку."""
        for number, record in enumerate(self._records, 1):
            print(f"  {number:>2}. {record}")

    @property
    def records(self) -> tuple[AuditRecord, ...]:
        """Копія записів лише для читання."""
        return tuple(self._records)

    def __len__(self) -> int:
        """Кількість записів у журналі."""
        return len(self._records)


class UserAccount:
    """Обліковий запис (Has-A): користувач, сеанс і журнал аудиту."""

    # account[key]: ключі для читання та ключі для запису з типом.
    READABLE_KEYS = ("user", "session", "username", "email", "role", "active")
    WRITABLE_KEYS = {"user": User, "email": str}

    def __init__(
        self,
        user: User,
        audit_log: Optional[AuditLog] = None,
        clock: Clock = utc_now,
    ) -> None:
        """Об'єднати користувача з журналом; сеанс - після входу."""
        if not isinstance(user, User):
            raise TypeError("user має бути об'єктом User")
        self._user = user
        self._clock = clock
        self._audit = audit_log if audit_log is not None else AuditLog(clock)
        self._session: Optional[Session] = None

    def login(self, username: str, password: str, ip: str) -> bool:
        """Увійти; сеанс створюється лише після успішної перевірки."""
        ip = normalize_ip(ip)
        reason = self._failure_reason(username, password)
        if reason:
            details = f"reason={reason}, ip={ip}"
            self._audit.add_log(username, LOGIN_FAILURE, details)
            return False
        self._session = Session(ip, self._clock)
        self._session.touch()
        self._audit.add_log(username, LOGIN_SUCCESS, f"ip={ip}")
        return True

    def _failure_reason(self, username: str, password: str) -> str:
        """Повернути причину відмови або "", якщо все гаразд."""
        if username != self._user.username:
            return "unknown_user"
        if not self._user.active:
            return "account_inactive"
        if not self._user.check_password(password):
            return "wrong_password"
        return ""

    def is_authenticated(self) -> bool:
        """Перевірити сеанс; успішна перевірка вважається активністю."""
        if self._session is None:
            return False
        if not self._user.active:
            self._close_session(SESSION_REVOKED, "reason=account_inactive")
            return False
        if not self._session.is_active(SESSION_TIMEOUT_SEC):
            # Прострочений сеанс не подовжуємо, а закриваємо.
            details = f"idle>{SESSION_TIMEOUT_SEC}s"
            self._close_session(SESSION_EXPIRED, details)
            return False
        self._session.touch()
        return True

    def logout(self) -> bool:
        """Вийти із системи; False, якщо сеансу не було."""
        if self._session is None:
            return False
        self._close_session(LOGOUT)
        return True

    def _close_session(self, action: str, details: str = "") -> None:
        """Закрити сеанс і записати подію в журнал аудиту."""
        ip = self._session.ip
        self._session = None
        note = f"{details}, ip={ip}" if details else f"ip={ip}"
        self._audit.add_log(self._user.username, action, note)

    def __getitem__(self, key: str) -> object:
        """account[key]: лише дозволені атрибути, без хешу і солі."""
        if key not in self.READABLE_KEYS:
            raise KeyError(f"Невідомий ключ: {key!r}")
        if key == "user":
            return self._user
        if key == "session":
            return self._session
        return getattr(self._user, key)

    def __setitem__(self, key: str, value: object) -> None:
        """account[key] = value: лише user та email, з типом."""
        if key not in self.WRITABLE_KEYS:
            raise KeyError(f"Ключ {key!r} не можна змінювати")
        expected = self.WRITABLE_KEYS[key]
        if not isinstance(value, expected):
            raise TypeError(
                f"account[{key!r}] очікує {expected.__name__}, "
                f"а отримано {type(value).__name__}"
            )
        if key == "user":
            if self._session is not None:
                self._close_session(LOGOUT, "reason=user_replaced")
            self._user = value
        else:
            self._user.email = value  # формат перевіряє сетер email

    def __str__(self) -> str:
        """Користувач і стан сеансу."""
        state = f"сеанс: {self._session}" if self._session else "без сеансу"
        return f"{self._user} | {state}"


# ---------------------------------------------------------------------
# Демонстрація (команда demo). Паролі тут лише навчальні.

DEMO_STUDENT_PASSWORD = "Lviv#Polytech2026"
DEMO_ADMIN_PASSWORD = "Adm1n!Secure#2026"


def _section(title: str) -> None:
    """Вивести заголовок розділу демонстрації."""
    print(f"\n=== {title} ===")


def _try_get(account: UserAccount, key: str) -> None:
    """Прочитати account[key] і показати результат або виняток."""
    try:
        value = account[key]
    except KeyError as error:
        print(f"  account[{key!r}] -> KeyError: {error.args[0]}")
    else:
        print(f"  account[{key!r}] -> {value!r}")


def _try_set(account: UserAccount, key: str, value: object) -> None:
    """Записати account[key] = value і показати результат."""
    target = f"account[{key!r}] = {value!r}"
    try:
        account[key] = value
    except (KeyError, TypeError, ValueError) as error:
        print(f"  {target} -> {type(error).__name__}: {error.args[0]}")
    else:
        print(f"  {target} -> OK")


def _create_users() -> tuple[User, Admin]:
    """Створити студента й адміністратора, показати хешування."""
    _section("1. Користувачі та зберігання паролів")
    student = User("andrii", "andrii_savchenko@lpnu.ua", role="student")
    User._derive_key("fdsfdsaf","54353")
    started = time.perf_counter()
    student.set_password(DEMO_STUDENT_PASSWORD)
    elapsed = time.perf_counter() - started
    admin = Admin(
        "olena_admin",
        "olena_k@lpnu.ua",
        permissions=["reports:read"],
        password=DEMO_ADMIN_PASSWORD,
    )
    print(f"  {student}")
    print(f"  {admin}")
    print(
        f"  PBKDF2-HMAC-SHA256: {PBKDF2_ITERATIONS} ітерацій, сіль "
        f"{SALT_SIZE} байт, один хеш за {elapsed:.2f} с"
    )
    print(f"  Атрибути об'єкта: {', '.join(vars(student))}")
    found = hasattr(student, "__password_hash")
    print(f"  hasattr(student, '__password_hash') -> {found}")
    return student, admin


def _demo_login(account: UserAccount) -> None:
    """Показати невдалий і успішний вхід."""
    _section("2. Вхід у систему")
    ok = account.login("andrii", "WrongPass#2026", "10.0.0.66")
    print(f"  login('andrii', <неправильний пароль>, '10.0.0.66') -> {ok}")
    ok = account.login("andrii", DEMO_STUDENT_PASSWORD, "192.168.1.10")
    print(f"  login('andrii', <правильний пароль>, '192.168.1.10') -> {ok}")
    print(f"  is_authenticated() -> {account.is_authenticated()}")
    print(f"  Сеанс: {account['session']}")


def _demo_email(account: UserAccount) -> None:
    """Показати зміну email із перевіркою формату."""
    _section("3. Зміна email (@property + re)")
    attempts = (
        "andrii_s@lpnu.ua",
        "andrii.s@lpnu.ua",
        "1andrii@lpnu.ua",
        "an@lpnu.ua",
        "andrii@localhost",
        42,
    )
    for value in attempts:
        _try_set(account, "email", value)
    print(f"  Поточний email: {account['email']}")


def _demo_items(account: UserAccount) -> None:
    """Показати __getitem__ і __setitem__ разом з помилками."""
    _section("4. Доступ через account[key]")
    for key in ("username", "role", "password_hash", "_User__password_hash"):
        _try_get(account, key)
    _try_set(account, "role", "admin")
    _try_set(account, "user", "andrii")


def _demo_admin(admin: Admin) -> None:
    """Показати дозволи адміністратора."""
    _section("5. Права адміністратора (Admin успадковує User)")
    admin.grant_permission("users:deactivate")
    print("  grant_permission('users:deactivate')")
    print(
        "  has_permission('users:deactivate') -> "
        f"{admin.has_permission('users:deactivate')}"
    )
    admin.revoke_permission("reports:read")
    print("  revoke_permission('reports:read')")
    print(
        "  has_permission('reports:read') -> "
        f"{admin.has_permission('reports:read')}"
    )
    print(f"  {admin}")
    print(f"  isinstance(admin, User) -> {isinstance(admin, User)}")


def _demo_timeout(account: UserAccount, clock: OffsetClock) -> None:
    """Показати подовження сеансу і завершення за тайм-аутом."""
    _section(f"6. Тайм-аут сеансу ({SESSION_TIMEOUT_SEC} с без дій)")
    clock.skip(14 * 60)
    active = account.is_authenticated()
    print(f"  Минуло 14 хв: is_authenticated() -> {active}")
    print("  (успішна перевірка оновила last_activity)")
    clock.skip(16 * 60)
    print(
        "  Минуло ще 16 хв без дій: is_authenticated() -> "
        f"{account.is_authenticated()}"
    )
    print(f"  account['session'] -> {account['session']!r}")


def _demo_logout(account: UserAccount, clock: OffsetClock) -> None:
    """Показати вихід із системи."""
    _section("7. Вихід із системи")
    ok = account.login("andrii", DEMO_STUDENT_PASSWORD, "192.168.1.10")
    print(f"  login(...) -> {ok}")
    clock.skip(5 * 60)
    print(f"  logout() -> {account.logout()}")
    print(f"  is_authenticated() -> {account.is_authenticated()}")
    print(f"  logout() вдруге -> {account.logout()}")


def _demo_deactivation(
    account: UserAccount, admin_account: UserAccount, audit: AuditLog
) -> None:
    """Адміністратор деактивує студента: сеанс і вхід блокуються."""
    _section("8. Деактивація користувача адміністратором")
    account.login("andrii", DEMO_STUDENT_PASSWORD, "192.168.1.10")
    ok = admin_account.login("olena_admin", DEMO_ADMIN_PASSWORD, "10.0.0.5")
    print(f"  Адміністратор увійшов: {ok}")
    admin = admin_account["user"]
    if admin_account.is_authenticated() and admin.has_permission(
        "users:deactivate"
    ):
        account["user"].deactivate()
        audit.add_log("olena_admin", "user_deactivated", "target=andrii")
        print("  Є дозвіл users:deactivate -> andrii деактивовано")
    print(
        "  is_authenticated() студента -> "
        f"{account.is_authenticated()} (сеанс відкликано)"
    )
    ok = account.login("andrii", DEMO_STUDENT_PASSWORD, "192.168.1.10")
    print(f"  login з правильним паролем -> {ok} (обліковий запис неактивний)")


def _demo_audit(audit: AuditLog) -> None:
    """Вивести журнал аудиту і показати, що він захищений."""
    _section("9. Журнал аудиту (AuditLog.show_all)")
    audit.show_all()
    passwords = (DEMO_STUDENT_PASSWORD, DEMO_ADMIN_PASSWORD, "WrongPass")
    leaked = any(
        secret in str(record)
        for record in audit.records
        for secret in passwords
    )
    print(f"  Записів: {len(audit)}; паролі в журналі: {leaked}")
    try:
        audit.records[0].action = "edited"
    except FrozenInstanceError as error:
        print(f"  Спроба змінити запис -> FrozenInstanceError: {error}")


def run_demo() -> None:
    """Показати всі можливості класів Завдання 1."""
    clock = OffsetClock()
    audit = AuditLog(clock)
    student, admin = _create_users()
    account = UserAccount(student, audit, clock)
    admin_account = UserAccount(admin, audit, clock)
    _demo_login(account)
    _demo_email(account)
    _demo_items(account)
    _demo_admin(admin)
    _demo_timeout(account, clock)
    _demo_logout(account, clock)
    _demo_deactivation(account, admin_account, audit)
    _demo_audit(audit)


if __name__ == "__main__":
    run_demo()

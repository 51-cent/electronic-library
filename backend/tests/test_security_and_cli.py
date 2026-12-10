from io import StringIO
from types import SimpleNamespace

from app.core.security import hash_password, verify_password
from app.scripts import create_admin, seed

ADMIN_ARGS = [
    '--username',
    'admin',
    '--first-name',
    'Имя',
    '--last-name',
    'Фамилия',
    '--email',
    'admin@example.com',
]


def test_password_is_hashed_with_argon2_and_can_be_verified() -> None:
    plain = 'correct-test-password'
    hashed = hash_password(plain)
    assert hashed.startswith('$argon2id$') and plain not in hashed
    assert verify_password(plain, hashed)
    assert not verify_password('wrong-password', hashed)
    assert not verify_password(plain, 'неизвестный_формат')


def test_invalid_password_is_not_disclosed_in_validation_output(
    monkeypatch, capsys
) -> None:
    plain = 'tiny'
    monkeypatch.setenv('ADMIN_PASSWORD', plain)
    assert create_admin.main(ADMIN_ARGS) == 1
    output = capsys.readouterr()
    assert 'password' in output.err and plain not in output.err + output.out


def test_noninteractive_admin_creation_requires_explicit_password(
    monkeypatch, capsys
) -> None:
    monkeypatch.delenv('ADMIN_PASSWORD', raising=False)
    monkeypatch.setattr(create_admin.sys, 'stdin', StringIO())
    assert create_admin.main(ADMIN_ARGS) == 1
    assert 'ADMIN_PASSWORD' in capsys.readouterr().err


def test_interactive_password_confirmation(monkeypatch, capsys) -> None:
    monkeypatch.delenv('ADMIN_PASSWORD', raising=False)
    monkeypatch.setattr(
        create_admin.sys, 'stdin', SimpleNamespace(isatty=lambda: True)
    )
    answers = iter(['first-secret-password', 'second-secret-password'])
    monkeypatch.setattr(create_admin, 'getpass', lambda prompt: next(answers))
    assert create_admin.main(ADMIN_ARGS) == 1
    output = capsys.readouterr().err
    assert 'не совпадают' in output and 'secret-password' not in output


def test_demo_seed_is_disabled_in_production(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        seed, 'get_settings', lambda: SimpleNamespace(app_env='production')
    )
    assert seed.main([]) == 1
    assert 'development' in capsys.readouterr().err

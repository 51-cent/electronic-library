import argparse
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config


def main(*, reload: bool = True) -> None:
    backend_dir = Path(__file__).resolve().parent
    command.upgrade(Config(str(backend_dir / 'alembic.ini')), 'head')
    args = [
        sys.executable,
        '-m',
        'uvicorn',
        'app.main:app',
        '--app-dir',
        str(backend_dir),
        '--host',
        '0.0.0.0',
        '--port',
        '8000',
    ]
    if reload:
        args.extend(('--reload', '--reload-dir', str(backend_dir)))
    os.execv(sys.executable, args)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='Применить миграции и запустить API.'
    )
    parser.add_argument(
        '--no-reload',
        action='store_true',
        help='Отключить перезапуск API при изменениях в исходниках.',
    )
    main(reload=not parser.parse_args().no_reload)

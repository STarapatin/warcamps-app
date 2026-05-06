"""pytest: запускать из tools/rust-wiki-mirror/.

Рутовый conftest.py добавляет каталог в sys.path, чтобы импорт `rust_wiki_mirror.*`
работал без установки пакета. Запуск:

    cd tools/rust-wiki-mirror
    python3 -m pytest tests -q
"""

from __future__ import annotations

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

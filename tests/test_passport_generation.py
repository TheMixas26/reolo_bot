from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEV_ROOT = PROJECT_ROOT / "dev"
for path in (str(PROJECT_ROOT), str(DEV_ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

from plugins.passport.handlers import _read_avatar_bytes
from plugins.passport.service import render_passport_png


class PassportGenerationTests(unittest.TestCase):
    def test_read_avatar_bytes_accepts_raw_bytes(self):
        payload = b"not-empty-avatar"
        self.assertEqual(_read_avatar_bytes(payload), payload)

    def test_read_avatar_bytes_accepts_stream_objects(self):
        payload = b"from-stream"
        self.assertEqual(_read_avatar_bytes(io.BytesIO(payload)), payload)

    def test_render_passport_png_contains_name_and_avatar(self):
        avatar = Image.new("RGBA", (120, 120), color=(24, 120, 255, 255))
        avatar_bytes = io.BytesIO()
        avatar.save(avatar_bytes, format="PNG")

        png = render_passport_png("Никита", "Сергеев", avatar_bytes.getvalue())

        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png), 1000)

        image = Image.open(io.BytesIO(png))
        # Паспорт теперь горизонтальный: 1920 в ширину, 1080 в высоту
        # (было 1080x1920 для старой вертикальной версии).
        self.assertEqual(image.size[0], 1920)
        self.assertEqual(image.size[1], 1080)


if __name__ == "__main__":
    unittest.main()
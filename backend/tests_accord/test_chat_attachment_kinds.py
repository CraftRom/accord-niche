"""Video notes and GIFs from a customer reach the manager.

Before, no chat handler matched a Telegram video note («кружечок») or an
animation, so those messages disappeared without any reply.
"""
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "t" * 32)
os.environ.setdefault("BOT_TOKEN", "777001:TESTTOKEN")


def _message(**fields):
    base = dict(photo=None, document=None, video=None, video_note=None, animation=None, voice=None)
    base.update(fields)
    return SimpleNamespace(**base)


@pytest.mark.parametrize("module", ["order_chat", "support_chat"])
def test_video_note_and_animation_are_attachments(module):
    service = __import__(f"shop.services.{module}", fromlist=["describe_attachment"])
    note = service.describe_attachment(_message(video_note=SimpleNamespace(file_id="vn")))
    assert note == {"file_id": "vn", "file_kind": "video", "file_name": "Відеоповідомлення.mp4"}
    gif = service.describe_attachment(_message(animation=SimpleNamespace(file_id="an", mime_type="video/mp4", file_name=None)))
    assert gif["file_id"] == "an" and gif["file_kind"] == "video"
    still = service.describe_attachment(_message(animation=SimpleNamespace(file_id="g", mime_type="image/gif", file_name="x.gif")))
    assert still["file_kind"] == "document" and still["file_name"] == "x.gif"


def test_chat_handler_accepts_video_notes_and_animations():
    source = (BACKEND / "bot/handlers/chat.py").read_text()
    assert "F.video_note" in source and "F.animation" in source

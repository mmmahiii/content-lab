"""A reference photo from the request must never be saved as a new Gemini image."""

import base64
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.genai import interactions

from content_lab_factory.providers.images import GeminiImageProvider, ImageProviderError


def test_no_output_does_not_reuse_input_or_pictures_from_the_previous_turn(image_file):
    ref = image_file()
    image = {
        "type": "image",
        "mime_type": "image/png",
        "data": base64.b64encode(ref.read_bytes()).decode(),
    }
    reply = interactions.Interaction.model_validate(
        {
            "id": "interactions-test",
            "status": "completed",
            "steps": [
                {"type": "model_output", "content": [image]},
                {"type": "user_input", "content": [image]},
                {"type": "model_output", "content": [{"type": "text", "text": "Unable to draw"}]},
            ],
        }
    )
    assert reply.output_image is None
    client = Mock()
    client.interactions.create.return_value = reply
    provider = GeminiImageProvider("unused", "gemini-3.1-flash-lite-image", client=client)
    with pytest.raises(ImageProviderError, match="no image"):
        provider.generate("A different dish", references=[ref])
    client.interactions.create.assert_called_once()


def test_step_fallback_only_accepts_a_fresh_model_image(image_file):
    photo = image_file("ref.png").read_bytes()
    new = image_file("new.png", size=(120, 200)).read_bytes()
    client = Mock()
    client.interactions.create.return_value = SimpleNamespace(
        steps=[
            SimpleNamespace(type="user_input", content=[SimpleNamespace(type="image", data=photo)]),
            SimpleNamespace(type="model_output", content=[SimpleNamespace(type="image", data=new)]),
        ]
    )
    provider = GeminiImageProvider("unused", "gemini-3.1-flash-lite-image", client=client)
    assert provider.generate("A different dish").png == new

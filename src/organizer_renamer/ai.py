from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from pathlib import Path

from .index import IndexEntry
from .validation import normalize_model_output


class LmStudioRenamer:
    def __init__(
        self,
        model_name: str,
        prompt: str,
        filename_format: str,
        *,
        api_base_url: str | None = None,
        temperature: float = 0.2,
        enable_thinking: bool = True,
    ) -> None:
        self.model_name = model_name
        self.prompt = prompt
        self.filename_format = filename_format
        self.api_base_url = api_base_url.rstrip("/") if api_base_url else None
        self.temperature = temperature
        self.enable_thinking = enable_thinking
        self._model = None

    def suggest(
        self,
        *,
        preview_path: Path,
        entry: IndexEntry,
        last_error: str | None = None,
    ) -> str:
        prompt = build_prompt(
            user_prompt=self.prompt,
            filename_format=self.filename_format,
            original_name=entry.old_name,
            relative_path=entry.original_path,
            last_error=last_error,
        )
        if self.api_base_url:
            return self._suggest_via_openai_compatible_api(preview_path, prompt)

        try:
            import lmstudio as lms
        except ImportError as exc:  # pragma: no cover - dependency guard
            raise RuntimeError("lmstudio>=1.1.0 is required for auto mode.") from exc

        if self._model is None:
            self._model = lms.llm(self.model_name)

        image_handle = lms.prepare_image(str(preview_path))
        chat = lms.Chat()
        chat.add_user_message(prompt, images=[image_handle])
        prediction = self._model.respond(chat)
        return normalize_model_output(_prediction_text(prediction))

    def _suggest_via_openai_compatible_api(self, preview_path: Path, prompt: str) -> str:
        if not self.api_base_url:
            raise RuntimeError("api_base_url is not configured.")

        image_data = base64.b64encode(preview_path.read_bytes()).decode("ascii")
        payload = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{image_data}"
                            },
                        },
                    ],
                }
            ],
            "temperature": self.temperature,
            "enable_thinking": self.enable_thinking,
            "stream": False,
        }
        request = urllib.request.Request(
            f"{self.api_base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                raw = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"LM Studio API returned HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach LM Studio API: {exc.reason}") from exc

        try:
            content = raw["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Unexpected LM Studio API response: {raw}") from exc

        return normalize_model_output(content)


def build_prompt(
    *,
    user_prompt: str,
    filename_format: str,
    original_name: str,
    relative_path: str,
    last_error: str | None = None,
) -> str:
    correction = ""
    if last_error:
        correction = (
            "\nYour previous answer was rejected: "
            f"{last_error}\nReturn a corrected answer only."
        )

    return f"""{user_prompt}

Task:
Create a filename stem for the document shown in the image.

Original filename: {original_name}
Original relative path: {relative_path}

Use meaningful hints from the original filename when they appear intentional.
For example, preserve person names, tax labels, vendors, product names, invoice
types, object names, and other useful context if the image supports them.

Required output:
- Return exactly one line.
- Return only the filename stem, with no extension.
- Format: {filename_format}
- Concrete format: YYYY-MM-DD - Title
- Title must be 1-100 characters.
- Title may contain only ASCII letters, digits, and single spaces.
- Do not use punctuation, umlauts, slashes, colons, quotes, markdown, or comments.
- If no clear date or useful title can be inferred, return exactly MANUAL_REQUIRED.
{correction}"""


def _prediction_text(prediction: object) -> object:
    for attribute in ("content", "text", "response"):
        value = getattr(prediction, attribute, None)
        if value is not None:
            return value
    return prediction

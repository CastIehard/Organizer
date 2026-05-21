from __future__ import annotations

from organizer_renamer.ai import build_prompt


def test_prompt_includes_original_filename_and_path() -> None:
    prompt = build_prompt(
        user_prompt="Name this document.",
        filename_format="YYYY-MM-DD - <Title>",
        original_name="Steuer von Taro.pdf",
        relative_path="Taxes/Steuer von Taro.pdf",
    )

    assert "Original filename: Steuer von Taro.pdf" in prompt
    assert "Original relative path: Taxes/Steuer von Taro.pdf" in prompt
    assert "preserve person names" in prompt

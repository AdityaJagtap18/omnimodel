"""Tokenization for SFT training rows.

Replaces the old `f"{instruction}\\n{input}\\nAnswer: {output}"` string-concat format (which
ignored the model's own chat template entirely) with the tokenizer's real `apply_chat_template`
when one exists, and supports masking prompt tokens out of the loss (`-100`) so the model is
scored on the completion only -- see docs/model-studio/DATASET_AND_TOKENIZATION.md §Loss masking.
Falls back to the old plain format only for a tokenizer that genuinely has no chat template,
rather than fabricating one.
"""

from torch.utils.data import Dataset as TorchDataset


class ChatSFTDataset(TorchDataset):
    def __init__(self, rows: list[dict], tokenizer, max_seq_length: int, train_on_completions_only: bool):
        self.rows = rows
        self.tokenizer = tokenizer
        self.max_seq_length = max_seq_length
        self.train_on_completions_only = train_on_completions_only

    def __len__(self) -> int:
        return len(self.rows)

    @staticmethod
    def _messages_for(row: dict) -> list[dict]:
        user_content = row.get("instruction", "")
        if row.get("input"):
            user_content = f"{user_content}\n{row['input']}"
        return [
            {"role": "user", "content": user_content},
            {"role": "assistant", "content": row.get("output", "")},
        ]

    def __getitem__(self, idx: int) -> dict:
        row = self.rows[idx]
        messages = self._messages_for(row)
        tok = self.tokenizer

        if getattr(tok, "chat_template", None):
            full_text = tok.apply_chat_template(messages, tokenize=False)
            prompt_text = tok.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
        else:
            # No chat template available on this tokenizer -- keep the old plain format rather
            # than guessing at one; see docs/model-studio/DATASET_AND_TOKENIZATION.md §Chat templates.
            prompt_text = f"{messages[0]['content']}\nAnswer: "
            full_text = f"{prompt_text}{messages[1]['content']}"

        full_ids = tok(full_text, truncation=True, max_length=self.max_seq_length, add_special_tokens=False)[
            "input_ids"
        ]
        labels = list(full_ids)

        if self.train_on_completions_only:
            prompt_ids = tok(prompt_text, truncation=True, max_length=self.max_seq_length, add_special_tokens=False)[
                "input_ids"
            ]
            prompt_len = min(len(prompt_ids), len(full_ids))
            for i in range(prompt_len):
                labels[i] = -100

        return {"input_ids": full_ids, "labels": labels}

"""CPU-only unit tests for the real training-configuration surface added to the Trainer-based
pipeline (app/ml/training_args.py, app/ml/qlora_runner.py, app/ml/sft_dataset.py,
app/workers/jobs/training.py's _validate_target_modules). No GPU required. `transformers` itself
is a worker-gpu-only dependency (see Dockerfile.worker-gpu / docs/backend/08-docker-architecture.md
§8.2) that CI's backend job deliberately does not install (requirements-test.txt pulls in only
requirements.txt, never requirements-gpu.txt) -- the classes that build real TrainingArguments/
BitsAndBytesConfig objects are skipped there and run for real only where transformers is present
(this project's local dev venv, or inside worker-gpu). Every GPU-execution-dependent behavior
here is classified NOT TESTED / BLOCKED — GPU REQUIRED in
docs/model-studio/CONFIGURATION_CAPABILITY_MATRIX.md and was checked separately, for real, on the
local RTX 5060 Ti (see that doc's capability matrix for the exact runs).
"""

import importlib.util

import pytest
import torch

from app.ml.qlora_runner import build_bnb_config
from app.ml.sft_dataset import ChatSFTDataset
from app.workers.jobs.training import _validate_target_modules
from app.ml.training_args import (
    UnsupportedTrainingConfigError,
    build_training_arguments,
    precision_torch_dtype,
    resolve_optimizer,
    resolve_precision,
    resolve_scheduler,
)

def _has_trainer() -> bool:
    # transformers itself ends up installed even outside worker-gpu as a transitive dependency
    # of sentence-transformers (see requirements.txt) -- but accelerate, which Trainer requires
    # at construction time, is worker-gpu-only (requirements-gpu.txt) and is NOT pulled in
    # transitively, so check both rather than assuming transformers alone means Trainer works.
    return importlib.util.find_spec("transformers") is not None and importlib.util.find_spec("accelerate") is not None


_HAS_TRAINER = _has_trainer()
_needs_transformers = pytest.mark.skipif(
    not _HAS_TRAINER,
    reason="transformers.Trainer requires accelerate, a worker-gpu-only dependency not installed in this environment",
)


class TestResolveOptimizer:
    def test_default_used_when_absent(self):
        assert resolve_optimizer({}, default="adamw_torch") == "adamw_torch"

    def test_default_used_when_explicitly_null(self):
        # The schema allows `optimizer: null` so the method-specific default (full -> 8bit,
        # lora/qlora -> adamw_torch) applies -- must not be treated as the literal string "None".
        assert resolve_optimizer({"optimizer": None}, default="adamw_bnb_8bit") == "adamw_bnb_8bit"

    def test_explicit_value_respected(self):
        assert resolve_optimizer({"optimizer": "sgd"}, default="adamw_torch") == "sgd"

    def test_unsupported_optimizer_rejected(self):
        with pytest.raises(UnsupportedTrainingConfigError):
            resolve_optimizer({"optimizer": "lamb"}, default="adamw_torch")


class TestResolveScheduler:
    def test_default_constant(self):
        assert resolve_scheduler({}) == "constant"

    def test_explicit_value(self):
        assert resolve_scheduler({"lrSchedulerType": "cosine"}) == "cosine"

    def test_unsupported_rejected(self):
        with pytest.raises(UnsupportedTrainingConfigError):
            resolve_scheduler({"lrSchedulerType": "one_cycle"})


class TestResolvePrecision:
    def test_default_fp16(self):
        assert resolve_precision({}) == "fp16"

    @pytest.mark.parametrize("precision,dtype", [("bf16", torch.bfloat16), ("fp16", torch.float16), ("fp32", torch.float32)])
    def test_maps_to_torch_dtype(self, precision, dtype):
        assert precision_torch_dtype(precision) is dtype

    def test_unsupported_rejected(self):
        with pytest.raises(UnsupportedTrainingConfigError):
            resolve_precision({"precision": "int8"})


@_needs_transformers
class TestBuildTrainingArguments:
    def test_batch_size_and_gradient_accumulation_reach_trainer_args(self, tmp_path):
        args = build_training_arguments(
            output_dir=str(tmp_path),
            hp={"batchSize": 4, "gradientAccumulationSteps": 8, "warmupRatio": 0.1, "maxGradNorm": 2.0},
            epochs=3,
            learning_rate=0.0002,
            seed=42,
            optimizer="adamw_torch",
            scheduler="cosine",
            # bf16 is validated against real hardware by transformers itself (good -- that's the
            # "don't let an unsupported precision reach the worker" check from the spec) and this
            # CPU-only test host has no GPU/bf16 support, so fp16 is used here to isolate the
            # batch/accumulation/scheduler mapping being tested; bf16 plumbing is covered below.
            precision="fp16",
            checkpoint_interval_steps=10,
            gradient_checkpointing=True,
        )
        assert args.per_device_train_batch_size == 4
        assert args.gradient_accumulation_steps == 8
        assert args.num_train_epochs == 3
        assert getattr(args, "warmup_ratio", None) == 0.1 or args.warmup_steps == 0.1
        assert args.max_grad_norm == 2.0
        assert args.lr_scheduler_type.value == "cosine" or args.lr_scheduler_type == "cosine"
        assert args.optim.value == "adamw_torch" or args.optim == "adamw_torch"
        assert args.bf16 is False
        assert args.fp16 is True
        assert args.seed == 42
        assert args.save_steps == 10
        assert args.logging_steps == 10
        assert args.eval_strategy.value == "no" or args.eval_strategy == "no"

    def test_bf16_rejected_on_hardware_that_cannot_support_it(self, tmp_path):
        # Real validation, not a bug: transformers itself refuses bf16 on hardware that can't do
        # it (this CPU-only test host included) rather than silently training in another dtype --
        # exactly what spec Part 4.4 asks for ("do not allow an unsupported precision mode to
        # reach the worker").
        if torch.cuda.is_available():
            pytest.skip("this check only fires on hosts without bf16 support (e.g. this CPU test host)")
        with pytest.raises(ValueError, match="bf16"):
            build_training_arguments(
                output_dir=str(tmp_path),
                hp={"batchSize": 1},
                epochs=1,
                learning_rate=0.0002,
                seed=42,
                optimizer="adamw_torch",
                scheduler="constant",
                precision="bf16",
                checkpoint_interval_steps=2,
                gradient_checkpointing=True,
            )

    def test_defaults_when_hp_missing_new_fields(self, tmp_path):
        # Older stored experiments' hyperparameters jsonb predates these fields entirely.
        args = build_training_arguments(
            output_dir=str(tmp_path),
            hp={"learningRate": 0.0002, "epochs": 1, "batchSize": 1, "warmupRatio": 0.0},
            epochs=1,
            learning_rate=0.0002,
            seed=42,
            optimizer="adamw_torch",
            scheduler="constant",
            precision="fp16",
            checkpoint_interval_steps=2,
            gradient_checkpointing=True,
        )
        assert args.gradient_accumulation_steps == 1
        assert args.max_grad_norm == 1.0


@_needs_transformers
class TestBuildBnbConfig:
    def test_4bit_nf4(self):
        cfg = build_bnb_config(4, torch.float16)
        assert cfg.load_in_4bit is True
        assert cfg.bnb_4bit_quant_type == "nf4"
        assert cfg.bnb_4bit_use_double_quant is True

    def test_8bit_real_not_aliased_to_4bit(self):
        # Previously the UI offered "8-bit" but the worker always ran 4-bit NF4 regardless --
        # this is the fix: 8-bit must produce a genuinely different, real config.
        cfg = build_bnb_config(8, torch.float16)
        assert cfg.load_in_8bit is True
        assert cfg.load_in_4bit is False

    def test_unsupported_bits_rejected(self):
        with pytest.raises(ValueError):
            build_bnb_config(16, torch.float16)


class _FakeTokenizer:
    """Duck-typed stand-in -- real HF tokenizers would need a network download in CI."""

    def __init__(self, has_chat_template: bool):
        self.chat_template = "{{ messages }}" if has_chat_template else None
        self.pad_token = "<pad>"
        self.eos_token = "<eos>"

    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=False):
        parts = [f"<{m['role']}>{m['content']}" for m in messages]
        text = "".join(parts)
        if add_generation_prompt:
            text += "<assistant>"
        return text

    def __call__(self, text, truncation=True, max_length=2048, add_special_tokens=False):
        # One token per character keeps prompt/full length relationships easy to assert on.
        ids = [ord(c) % 1000 for c in text][:max_length]
        return {"input_ids": ids}


class TestChatSFTDataset:
    ROW = {"instruction": "Summarize this invoice.", "input": "Invoice #1", "output": "Total: $100"}

    def test_uses_chat_template_when_available(self):
        ds = ChatSFTDataset([self.ROW], _FakeTokenizer(has_chat_template=True), max_seq_length=2048, train_on_completions_only=False)
        example = ds[0]
        assert len(example["input_ids"]) > 0
        assert example["labels"] == example["input_ids"]  # masking off -> labels == input_ids

    def test_falls_back_to_plain_format_without_chat_template(self):
        ds = ChatSFTDataset([self.ROW], _FakeTokenizer(has_chat_template=False), max_seq_length=2048, train_on_completions_only=False)
        example = ds[0]
        assert len(example["input_ids"]) > 0

    def test_completions_only_masks_prompt_tokens(self):
        ds = ChatSFTDataset([self.ROW], _FakeTokenizer(has_chat_template=True), max_seq_length=2048, train_on_completions_only=True)
        example = ds[0]
        assert len(example["labels"]) == len(example["input_ids"])
        # Some prefix must be masked (-100) and the tail (the completion) must not be.
        assert example["labels"][0] == -100
        assert example["labels"][-1] != -100
        assert example["labels"][-1] == example["input_ids"][-1]

    def test_train_on_all_tokens_when_disabled(self):
        ds = ChatSFTDataset([self.ROW], _FakeTokenizer(has_chat_template=True), max_seq_length=2048, train_on_completions_only=False)
        example = ds[0]
        assert -100 not in example["labels"]

    def test_truncation_respects_max_seq_length(self):
        ds = ChatSFTDataset([self.ROW], _FakeTokenizer(has_chat_template=True), max_seq_length=5, train_on_completions_only=False)
        example = ds[0]
        assert len(example["input_ids"]) <= 5


class TestValidateTargetModules:
    def test_passes_when_all_modules_exist(self):
        model = torch.nn.ModuleDict({"q_proj": torch.nn.Linear(4, 4), "v_proj": torch.nn.Linear(4, 4)})
        _validate_target_modules(model, ["q_proj", "v_proj"])  # must not raise

    def test_raises_on_missing_module_name(self):
        model = torch.nn.ModuleDict({"q_proj": torch.nn.Linear(4, 4)})
        with pytest.raises(ValueError, match="not found"):
            _validate_target_modules(model, ["q_proj", "does_not_exist"])

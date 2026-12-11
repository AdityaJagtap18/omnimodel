"""Real SFT training job, built on `transformers.Trainer`. Runs only inside worker-gpu
(torch/peft/bitsandbytes are never installed in api/worker-cpu -- see
docs/backend/08-docker-architecture.md §8.2). Implements the full lifecycle from
docs/backend/05-job-execution-and-state-machine.md §5.4 and the cancellation semantics from
§5.11.

Previously this ran a hand-rolled one-example-at-a-time loop that silently ignored `batchSize`
and `warmupRatio`, always trained on the full prompt+answer text with no loss masking, never used
the tokenizer's chat template, and saved the model only once at the very end. This version routes
through a real Trainer so every one of those settings actually reaches training -- see
docs/model-studio/TRAINING_CONFIGURATION_GUIDE.md for the full capability matrix of what's real.
"""

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import mlflow_client
from app.core.storage import resolve_storage_path
from app.ml.registry import NotImplementedAdaptationError, require_implemented
from app.ml.sft_dataset import ChatSFTDataset
from app.ml.training_args import (
    build_training_arguments,
    precision_torch_dtype,
    resolve_optimizer,
    resolve_precision,
    resolve_scheduler,
)
from app.models.base_model import BaseModelEntity
from app.models.dataset import Dataset
from app.models.experiment import Experiment, LossPoint
from app.models.trained_model import TrainedModel
from app.workers.job_runner import run_job


def _load_dataset_rows(dataset: Dataset) -> list[dict]:
    # storage_path may have been written by a Windows host process (backslash-separated) even
    # though this job always runs inside a Linux container -- normalize before splitting.
    parts = dataset.storage_path.replace("\\", "/").split("/")
    path = resolve_storage_path(*parts)
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def _validate_target_modules(model, target_modules: list[str]) -> None:
    """Real check against the model actually loaded -- not full architecture-aware discovery
    (docs/model-studio/MODEL_COMPATIBILITY.md marks that as a later phase), but an honest
    existence check rather than letting peft fail on a module name silently equivalent to 'none
    matched' for an unsupported architecture."""
    leaf_names = {name.rsplit(".", 1)[-1] for name, _ in model.named_modules()}
    missing = [m for m in target_modules if m not in leaf_names]
    if missing:
        raise ValueError(
            f"LoRA target modules not found on this model's architecture: {missing}. "
            f"Available leaf module names (sample): {sorted(leaf_names)[:40]}"
        )


def _make_tracking_callback(db: Session, experiment: Experiment, mlflow_run_id: str | None):
    """Builds a real transformers.TrainerCallback instance. Must subclass TrainerCallback (not
    just define on_log) -- Trainer's CallbackHandler invokes every lifecycle method
    (on_init_end, on_train_begin, etc.) on each callback, so a plain class missing those raises
    AttributeError the moment training starts. transformers is imported lazily here, not at
    module level, so api/worker-cpu can still import training.py without torch installed.

    Preserves this project's existing loss-point / MLflow / cancellation cadence (previously a
    manual `step % interval` check inside the loop) -- now driven by Trainer's own `on_log`
    event, fired every `logging_steps` (= training_checkpoint_interval_steps)."""
    from transformers import TrainerCallback

    class _TrackingCallback(TrainerCallback):
        last_loss: float | None = None
        cancelled: bool = False

        def on_log(self, args, state, control, logs=None, **kwargs):
            if logs is None or "loss" not in logs:
                return control
            import torch

            self.last_loss = float(logs["loss"])
            db.add(LossPoint(experiment_id=experiment.id, step=state.global_step, train_loss=self.last_loss))
            if torch.cuda.is_available():
                experiment.peak_vram_gb = torch.cuda.max_memory_allocated() / (1024**3)
            db.commit()
            if mlflow_run_id:
                try:
                    mlflow_client.log_metrics(mlflow_run_id, {"train_loss": self.last_loss}, step=state.global_step)
                except Exception:
                    pass
            db.refresh(experiment)
            if experiment.cancel_requested:
                self.cancelled = True
                control.should_training_stop = True
            return control

    return _TrackingCallback()


def run_training(job_id: str, payload: dict) -> None:
    experiment_id = uuid.UUID(payload["experiment_id"])

    def _body(db: Session, job):
        experiment = db.get(Experiment, experiment_id)
        if experiment is None:
            raise ValueError("experiment row no longer exists")
        if experiment.status != "queued":
            return  # already handled by another worker or a retry

        try:
            require_implemented(experiment.adaptation_method, experiment.objective)
        except NotImplementedAdaptationError as exc:
            experiment.status = "failed"
            experiment.error = str(exc)[:900]
            experiment.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise

        base = db.get(BaseModelEntity, experiment.base_model_id)
        dataset = db.get(Dataset, experiment.dataset_id)
        if base is None or dataset is None:
            experiment.status = "failed"
            experiment.error = "base model or dataset row no longer exists"
            experiment.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise ValueError(experiment.error)
        if base.source != "huggingface":
            experiment.status = "failed"
            experiment.error = f"Training from source '{base.source}' is not supported yet (huggingface only)."
            experiment.completed_at = datetime.now(timezone.utc)
            db.commit()
            raise ValueError(experiment.error)

        experiment.status = "running"
        experiment.started_at = datetime.now(timezone.utc)
        db.commit()

        import torch
        from peft import get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer

        settings = get_settings()
        hp = experiment.hyperparameters
        method = experiment.adaptation_method
        model = None

        try:
            torch.manual_seed(experiment.seed)
            torch.cuda.reset_peak_memory_stats()

            precision = resolve_precision(hp, default="fp16")
            optimizer = resolve_optimizer(hp, default="adamw_bnb_8bit" if method == "full" else "adamw_torch")
            scheduler = resolve_scheduler(hp)
            torch_dtype = precision_torch_dtype(precision)
            gradient_checkpointing = bool(hp.get("gradientCheckpointing", True))
            train_on_completions_only = bool(hp.get("trainOnCompletionsOnly", True))

            tokenizer = AutoTokenizer.from_pretrained(base.source_ref)
            if tokenizer.pad_token is None:
                tokenizer.pad_token = tokenizer.eos_token

            # Model loading and trainable-parameter setup differ per adaptation method (§7.1):
            # qlora quantizes the base model to 4- or 8-bit and trains a LoRA adapter on top; lora
            # trains the same shape of adapter but on an unquantized base model at the chosen
            # precision; full trains every base-model parameter directly, no adapter.
            if method == "qlora":
                from app.ml.qlora_runner import build_bnb_config, build_config

                bits = int(hp.get("quantizationBits", 4))
                model = AutoModelForCausalLM.from_pretrained(
                    base.source_ref, quantization_config=build_bnb_config(bits, torch_dtype), device_map="cuda:0"
                )
                if gradient_checkpointing:
                    model.gradient_checkpointing_enable()
                model.enable_input_require_grads()
                peft_config = build_config(hp)
                _validate_target_modules(model, peft_config.target_modules)
                model = get_peft_model(model, peft_config)
            elif method == "lora":
                from app.ml.lora_runner import build_config

                model = AutoModelForCausalLM.from_pretrained(
                    base.source_ref, torch_dtype=torch_dtype, device_map="cuda:0"
                )
                if gradient_checkpointing:
                    model.gradient_checkpointing_enable()
                model.enable_input_require_grads()
                peft_config = build_config(hp)
                _validate_target_modules(model, peft_config.target_modules)
                model = get_peft_model(model, peft_config)
            elif method == "full":
                model = AutoModelForCausalLM.from_pretrained(
                    base.source_ref, torch_dtype=torch_dtype, device_map="cuda:0"
                )
                if gradient_checkpointing:
                    model.gradient_checkpointing_enable()
                model.enable_input_require_grads()
            else:
                raise ValueError(f"Unsupported adaptation method for training: {method!r}")

            rows = _load_dataset_rows(dataset)
            if not rows:
                raise ValueError("dataset has no rows to train on")

            max_seq_length = int(hp.get("maxSeqLength", 2048))
            epochs = max(1, int(hp.get("epochs", 1)))
            learning_rate = float(hp.get("learningRate", 0.0002))

            train_dataset = ChatSFTDataset(rows, tokenizer, max_seq_length, train_on_completions_only)

            from transformers import DataCollatorForSeq2Seq

            collator = DataCollatorForSeq2Seq(tokenizer=tokenizer, padding=True, label_pad_token_id=-100)

            checkpoint_dir = resolve_storage_path("checkpoints", str(experiment.id))

            training_args = build_training_arguments(
                output_dir=str(checkpoint_dir),
                hp=hp,
                epochs=epochs,
                learning_rate=learning_rate,
                seed=experiment.seed,
                optimizer=optimizer,
                scheduler=scheduler,
                precision=precision,
                checkpoint_interval_steps=settings.training_checkpoint_interval_steps,
                gradient_checkpointing=gradient_checkpointing,
            )

            callback = _make_tracking_callback(db, experiment, experiment.mlflow_run_id)

            trainer = Trainer(
                model=model,
                args=training_args,
                train_dataset=train_dataset,
                data_collator=collator,
                callbacks=[callback],
            )

            model.train()
            trainer.train()

            last_loss = callback.last_loss
            cancelled = callback.cancelled
            step = trainer.state.global_step

            version_label = "v1"
            artifact_relpath = f"models/adapters/{experiment.id}/{version_label}"
            artifact_dir = resolve_storage_path(*artifact_relpath.split("/"))
            artifact_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(str(artifact_dir))
            adapter_size_mb = sum(f.stat().st_size for f in artifact_dir.rglob("*") if f.is_file()) / (1024**2)
            peak_vram = torch.cuda.max_memory_allocated() / (1024**3)

            experiment.final_train_loss = last_loss
            experiment.peak_vram_gb = peak_vram
            experiment.adapter_size_mb = adapter_size_mb
            experiment.completed_at = datetime.now(timezone.utc)

            if cancelled:
                experiment.status = "cancelled"
                db.commit()
                if experiment.mlflow_run_id:
                    try:
                        mlflow_client.end_run(experiment.mlflow_run_id, "KILLED")
                    except Exception:
                        pass
                job.result = {"experiment_id": str(experiment.id), "status": "cancelled"}
                return

            experiment.status = "completed"
            db.commit()

            trained_model = TrainedModel(
                display_id=f"{base.display_id}-{experiment.display_id}".lower(),
                name=f"{base.name} ({experiment.name})",
                base_model_id=base.id,
                adaptation_method=experiment.adaptation_method,
                objective=experiment.objective,
                task_type=experiment.task_type,
                artifact_path=artifact_relpath,
                version_label=version_label,
                size_on_disk_label=f"{adapter_size_mb:.1f} MB",
                eval_f1=None,
                status="ready",
                experiment_id=experiment.id,
                created_by=experiment.created_by,
            )
            db.add(trained_model)
            db.commit()

            if experiment.mlflow_run_id:
                try:
                    mlflow_client.log_metrics(
                        experiment.mlflow_run_id, {"final_train_loss": last_loss, "peak_vram_gb": peak_vram}, step=step
                    )
                    mlflow_client.end_run(experiment.mlflow_run_id, "FINISHED")
                except Exception:
                    pass

            job.result = {
                "experiment_id": str(experiment.id),
                "status": "completed",
                "trained_model_id": trained_model.display_id,
            }
        except Exception as exc:
            experiment.status = "failed"
            experiment.error = str(exc)[:900]
            experiment.completed_at = datetime.now(timezone.utc)
            db.commit()
            if experiment.mlflow_run_id:
                try:
                    mlflow_client.end_run(experiment.mlflow_run_id, "FAILED")
                except Exception:
                    pass
            raise
        finally:
            if model is not None:
                del model
            import torch as _torch

            _torch.cuda.empty_cache()

    run_job(job_id, _body)

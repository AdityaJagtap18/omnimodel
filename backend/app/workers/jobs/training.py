"""Real QLoRA SFT training job. Runs only inside worker-gpu (torch/peft/bitsandbytes are never
installed in api/worker-cpu -- see docs/backend/08-docker-architecture.md §8.2). Implements the
full lifecycle from docs/backend/05-job-execution-and-state-machine.md §5.4 and the cancellation
semantics from §5.11.
"""

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import mlflow_client
from app.core.storage import resolve_storage_path
from app.ml.registry import NotImplementedAdaptationError, require_implemented
from app.models.base_model import BaseModelEntity
from app.models.dataset import Dataset
from app.models.experiment import Experiment, LossPoint
from app.models.trained_model import TrainedModel
from app.workers.job_runner import run_job


def _load_dataset_texts(dataset: Dataset) -> list[str]:
    # storage_path may have been written by a Windows host process (backslash-separated) even
    # though this job always runs inside a Linux container -- normalize before splitting.
    parts = dataset.storage_path.replace("\\", "/").split("/")
    path = resolve_storage_path(*parts)
    texts = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            texts.append(f"{row.get('instruction', '')}\n{row.get('input', '')}\nAnswer: {row.get('output', '')}")
    return texts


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
        from transformers import AutoModelForCausalLM, AutoTokenizer

        settings = get_settings()
        hp = experiment.hyperparameters
        method = experiment.adaptation_method
        model = None

        try:
            torch.manual_seed(experiment.seed)
            torch.cuda.reset_peak_memory_stats()

            tokenizer = AutoTokenizer.from_pretrained(base.source_ref)
            if tokenizer.pad_token is None:
                tokenizer.pad_token = tokenizer.eos_token

            # Model loading and trainable-parameter setup differ per adaptation method (§7.1):
            # qlora quantizes the base model to 4-bit and trains a LoRA adapter on top; lora trains
            # the same shape of adapter but on an fp16 (unquantized) base model; full trains every
            # base-model parameter directly, no adapter.
            if method == "qlora":
                from app.ml.qlora_runner import build_bnb_config, build_config

                model = AutoModelForCausalLM.from_pretrained(
                    base.source_ref, quantization_config=build_bnb_config(), device_map="cuda:0"
                )
                model.gradient_checkpointing_enable()
                model.enable_input_require_grads()
                model = get_peft_model(model, build_config(hp))
            elif method == "lora":
                from app.ml.lora_runner import build_config

                model = AutoModelForCausalLM.from_pretrained(
                    base.source_ref, torch_dtype=torch.float16, device_map="cuda:0"
                )
                model.gradient_checkpointing_enable()
                model.enable_input_require_grads()
                model = get_peft_model(model, build_config(hp))
            elif method == "full":
                model = AutoModelForCausalLM.from_pretrained(
                    base.source_ref, torch_dtype=torch.float16, device_map="cuda:0"
                )
                model.gradient_checkpointing_enable()
                model.enable_input_require_grads()
            else:
                raise ValueError(f"Unsupported adaptation method for training: {method!r}")

            texts = _load_dataset_texts(dataset)
            if not texts:
                raise ValueError("dataset has no rows to train on")

            max_seq_length = int(hp.get("maxSeqLength", 2048))
            epochs = max(1, int(hp.get("epochs", 1)))
            learning_rate = float(hp.get("learningRate", 0.0002))

            if method == "full":
                from app.ml.full_runner import build_optimizer

                optimizer = build_optimizer(model, learning_rate)
            else:
                optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=learning_rate)

            model.train()
            step = 0
            cancelled = False
            last_loss = None

            for _epoch in range(epochs):
                if cancelled:
                    break
                for text in texts:
                    enc = tokenizer(text, return_tensors="pt", truncation=True, max_length=max_seq_length).to("cuda:0")
                    labels = enc["input_ids"].clone()
                    optimizer.zero_grad()
                    out = model(**enc, labels=labels)
                    loss = out.loss
                    loss.backward()
                    optimizer.step()
                    last_loss = loss.item()

                    if step % settings.training_checkpoint_interval_steps == 0:
                        db.add(LossPoint(experiment_id=experiment.id, step=step, train_loss=last_loss))
                        experiment.peak_vram_gb = torch.cuda.max_memory_allocated() / (1024**3)
                        db.commit()
                        if experiment.mlflow_run_id:
                            try:
                                mlflow_client.log_metrics(experiment.mlflow_run_id, {"train_loss": last_loss}, step=step)
                            except Exception:
                                pass
                        db.refresh(experiment)
                        if experiment.cancel_requested:
                            cancelled = True
                            break
                    step += 1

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

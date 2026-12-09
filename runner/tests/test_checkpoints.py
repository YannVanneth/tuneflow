"""Tests for periodic checkpoint syncing and resuming from the latest checkpoint (TRL & Unsloth)."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from types import SimpleNamespace

from tuneflow_runner.checkpoints import (
    CheckpointSyncCallback,
    find_latest_checkpoint,
    restore_latest_checkpoint,
    sync_checkpoint,
)
from tuneflow_runner.engines.trl_engine import TrlEngine
from tuneflow_runner.engines.unsloth_engine import UnslothEngine
from tuneflow_runner.interfaces import PreparedData, RunContext
from tuneflow_runner.jobspec import JobSpec


def _make_spec(tmp_path: Path, **overrides) -> JobSpec:
    base = {
        "spec_version": 1,
        "run_id": "run_ckpt_1",
        "engine": "trl",
        "model": {"base": "tiny/model", "chat_template": None, "load_in_4bit": False, "max_seq_len": 256},
        "data": {"url": "file:///tmp/data.jsonl", "format": "chat", "eval_split": 0.0},
        "method": {
            "type": "lora",
            "objective": "sft",
            "lora": {"r": 8, "alpha": 8, "dropout": 0, "target_modules": ["all-linear"]},
        },
        "train": {
            "epochs": 1,
            "lr": 1e-4,
            "batch_size": 1,
            "grad_accum": 1,
            "packing": False,
            "scheduler": "linear",
            "warmup_ratio": 0.0,
            "seed": 42,
            "save_every_steps": 10,
        },
        "post": {"eval": False, "compare_questions_url": None, "merge": False, "gguf": []},
        "outputs": [{"type": "local", "path": str(tmp_path / "out")}],
        "checkpoint_target": f"file://{tmp_path / 'ckpt_store'}",
        "callback": {"url": "http://localhost:8000/events", "token_env": "TF_CALLBACK_TOKEN"},
    }
    base.update(overrides)
    return JobSpec.model_validate(base)


class FakeReporter:
    def __init__(self):
        self.logs: list[tuple[str, str]] = []

    def log(self, line: str, level: str = "info") -> None:
        self.logs.append((level, line))

    def metric(self, step: int, **values: float) -> None:
        pass

    def status(self, status: str, message: str = "") -> None:
        pass

    def artifact(self, kind: str, uri: str, size_bytes: int | None = None, meta: dict | None = None) -> None:
        pass

    def failure(self, code: str, detail: str = "") -> None:
        pass


def _make_ctx(tmp_path: Path, spec: JobSpec) -> RunContext:
    train_path = tmp_path / "train.jsonl"
    train_path.write_text('{"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}]}\n')
    ctx = RunContext(spec=spec, workdir=tmp_path / "work", reporter=FakeReporter())
    ctx.workdir.mkdir(parents=True, exist_ok=True)
    ctx.dataset = PreparedData(train_path=train_path, eval_path=None, n_train=1, n_eval=0, format="chat")
    return ctx


def test_find_latest_checkpoint_picks_highest_step(tmp_path):
    (tmp_path / "checkpoint-10").mkdir()
    (tmp_path / "checkpoint-100").mkdir()
    (tmp_path / "checkpoint-20").mkdir()
    (tmp_path / "not-a-checkpoint").mkdir()
    assert find_latest_checkpoint(tmp_path) == tmp_path / "checkpoint-100"
    assert find_latest_checkpoint(tmp_path / "missing") is None


def test_sync_and_restore_checkpoint_file_target(tmp_path):
    spec = _make_spec(tmp_path)
    ctx = _make_ctx(tmp_path, spec)

    local_ckpt = ctx.workdir / "checkpoints" / "checkpoint-20"
    local_ckpt.mkdir(parents=True)
    (local_ckpt / "trainer_state.json").write_text('{"global_step": 20}')

    sync_checkpoint(local_ckpt, ctx)

    # Fresh machine with empty workdir restores checkpoint-20 from checkpoint_target.
    fresh_work = tmp_path / "work_resumed"
    fresh_work.mkdir()
    ctx2 = RunContext(spec=spec, workdir=fresh_work, reporter=FakeReporter())
    resumed = restore_latest_checkpoint(ctx2, fresh_work / "checkpoints")
    assert resumed is not None
    assert Path(resumed).name == "checkpoint-20"
    assert (Path(resumed) / "trainer_state.json").read_text() == '{"global_step": 20}'


def test_checkpoint_sync_callback_syncs_on_save(tmp_path):
    spec = _make_spec(tmp_path)
    ctx = _make_ctx(tmp_path, spec)
    out_dir = ctx.workdir / "checkpoints"
    ckpt = out_dir / "checkpoint-30"
    ckpt.mkdir(parents=True)
    (ckpt / "weights.bin").write_bytes(b"ok")

    cb = CheckpointSyncCallback(ctx)
    cb.on_save(SimpleNamespace(output_dir=str(out_dir)), SimpleNamespace(global_step=30), control=None)

    stored = tmp_path / "ckpt_store" / "checkpoint-30" / "weights.bin"
    assert stored.is_file() and stored.read_bytes() == b"ok"


def test_sync_and_restore_checkpoint_hf_target(tmp_path, monkeypatch):
    uploaded: list[dict] = []
    downloaded: list[dict] = []

    class FakeHfApi:
        def __init__(self, token: str):
            self.token = token

        def create_repo(self, repo_id: str, private: bool = True, exist_ok: bool = True):
            pass

        def upload_folder(self, **kw):
            uploaded.append(kw)

        def list_repo_files(self, repo_id: str):
            return [
                "checkpoints/run_ckpt_1/checkpoint-10/trainer_state.json",
                "checkpoints/run_ckpt_1/checkpoint-25/trainer_state.json",
            ]

        def snapshot_download(self, **kw):
            downloaded.append(kw)
            dest = Path(kw["local_dir"]) / "checkpoints" / "run_ckpt_1" / "checkpoint-25"
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "trainer_state.json").write_text('{"global_step": 25}')

    monkeypatch.setenv("TF_HF_TOKEN", "hf_test_secret")
    monkeypatch.setattr("huggingface_hub.HfApi", FakeHfApi)

    spec = _make_spec(
        tmp_path,
        outputs=[{"type": "hf_hub", "repo_id": "team/my-bot", "private": True, "token_env": "TF_HF_TOKEN"}],
        checkpoint_target="hf://team/my-bot/checkpoints/run_ckpt_1",
    )
    ctx = _make_ctx(tmp_path, spec)
    local_ckpt = ctx.workdir / "checkpoints" / "checkpoint-25"
    local_ckpt.mkdir(parents=True)
    (local_ckpt / "trainer_state.json").write_text('{"global_step": 25}')

    sync_checkpoint(local_ckpt, ctx)
    assert len(uploaded) == 1
    assert uploaded[0]["repo_id"] == "team/my-bot"
    assert uploaded[0]["path_in_repo"] == "checkpoints/run_ckpt_1/checkpoint-25"

    fresh_dir = tmp_path / "fresh_ckpts"
    resumed = restore_latest_checkpoint(ctx, fresh_dir)
    assert resumed is not None
    assert Path(resumed).name == "checkpoint-25"
    assert (Path(resumed) / "trainer_state.json").is_file()


def test_trl_engine_passes_resume_from_checkpoint_when_present(tmp_path, monkeypatch):
    spec = _make_spec(tmp_path)
    store_ckpt = tmp_path / "ckpt_store" / "checkpoint-40"
    store_ckpt.mkdir(parents=True)
    (store_ckpt / "trainer_state.json").write_text('{"global_step": 40}')

    ctx = _make_ctx(tmp_path, spec)
    train_calls: list[dict] = []

    class FakeModel:
        def save_pretrained(self, path: str):
            Path(path).mkdir(parents=True, exist_ok=True)

    class FakeTokenizer:
        def save_pretrained(self, path: str):
            Path(path).mkdir(parents=True, exist_ok=True)

    class FakeTrainer:
        model = FakeModel()

        def train(self, **kw):
            train_calls.append(kw)

        def save_model(self, path: str):
            Path(path).mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr("tuneflow_runner.engines.trl_engine.load_base", lambda _s: (FakeModel(), FakeTokenizer()))
    monkeypatch.setattr("tuneflow_runner.engines.trl_engine.load_datasets", lambda _d, _o: ([], None))
    monkeypatch.setattr("peft.LoraConfig", lambda **kw: kw)
    monkeypatch.setattr("peft.get_peft_model", lambda m, _c: m)
    captured_cbs: list = []

    def fake_build(objective, model, tokenizer, train_ds, eval_ds, args, callbacks):
        captured_cbs.extend(callbacks)
        return FakeTrainer()

    monkeypatch.setattr("tuneflow_runner.engines.trl_engine.build_trainer", fake_build)

    TrlEngine().train(ctx)
    assert len(train_calls) == 1
    assert Path(train_calls[0]["resume_from_checkpoint"]).name == "checkpoint-40"
    assert any(isinstance(cb, CheckpointSyncCallback) for cb in captured_cbs)


def test_unsloth_engine_passes_resume_from_checkpoint_when_present(tmp_path, monkeypatch):
    spec = _make_spec(tmp_path, engine="unsloth")
    store_ckpt = tmp_path / "ckpt_store" / "checkpoint-50"
    store_ckpt.mkdir(parents=True)
    (store_ckpt / "trainer_state.json").write_text('{"global_step": 50}')

    ctx = _make_ctx(tmp_path, spec)
    train_calls: list[dict] = []

    class FakeModel:
        def save_pretrained(self, path: str):
            Path(path).mkdir(parents=True, exist_ok=True)

    class FakeTokenizer:
        def save_pretrained(self, path: str):
            Path(path).mkdir(parents=True, exist_ok=True)

    class FakeTrainer:
        def train(self, **kw):
            train_calls.append(kw)

    fake_unsloth = types.ModuleType("unsloth")

    class FakeFLM:
        @staticmethod
        def from_pretrained(**kw):
            return FakeModel(), FakeTokenizer()

        @staticmethod
        def get_peft_model(model, **kw):
            return model

    fake_unsloth.FastLanguageModel = FakeFLM
    monkeypatch.setitem(sys.modules, "unsloth", fake_unsloth)
    monkeypatch.setattr("tuneflow_runner.engines.unsloth_engine.load_datasets", lambda _d, _o: ([], None))
    captured_cbs: list = []

    def fake_build(objective, model, tokenizer, train_ds, eval_ds, args, callbacks):
        captured_cbs.extend(callbacks)
        return FakeTrainer()

    monkeypatch.setattr("tuneflow_runner.engines.unsloth_engine.build_trainer", fake_build)

    UnslothEngine().train(ctx)
    assert len(train_calls) == 1
    assert Path(train_calls[0]["resume_from_checkpoint"]).name == "checkpoint-50"
    assert any(isinstance(cb, CheckpointSyncCallback) for cb in captured_cbs)

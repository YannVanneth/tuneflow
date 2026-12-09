import asyncio
import re
import typing
from pathlib import Path

import pytest
from pydantic import BaseModel
from sqlalchemy import inspect

from tests.fakes.llm import FakeLlm
from tuneflow_api.builds import schemas
from tuneflow_api.builds.errors import BUILD_ERRORS, build_message
from tuneflow_api.llm.prices import cost_usd, price_for
from tuneflow_api.llm.types import LlmError

ROOT = Path(__file__).resolve().parents[3]
TS = (ROOT / "apps/web/lib/builds-types.ts").read_text()


def ts_fields(name: str) -> set[str]:
    m = re.search(r"export interface " + name + r" \{(.*?)\n\}", TS, re.DOTALL)
    assert m, f"{name} missing from builds-types.ts"
    return set(re.findall(r"^\s+(\w+)\??:", m.group(1), re.MULTILINE))


def ts_union(name: str) -> set[str]:
    m = re.search(r"export type " + name + r" =(.*?);", TS, re.DOTALL)
    assert m, f"{name} missing from builds-types.ts"
    return set(re.findall(r'"(\w+)"', m.group(1)))


@pytest.mark.parametrize(
    "model",
    [schemas.NewBuild, schemas.SourceOut, schemas.UrlSource, schemas.GenEstimate, schemas.BuildOut,
     schemas.GenerateRequest, schemas.Message, schemas.ExampleOut, schemas.ExamplePage, schemas.ExamplePatch,
     schemas.MoreLikeThis],
    ids=lambda m: m.__name__,
)
def test_ts_mirror_matches_python(model):
    assert ts_fields(model.__name__) == set(model.model_fields)


@pytest.mark.parametrize("name", ["GoalId", "BuildStatus", "SourceStatus", "SourceKind", "Role", "IssueCode",
                                  "ExampleFilter"])
def test_ts_unions_match(name):
    assert ts_union(name) == set(typing.get_args(getattr(schemas, name)))


def test_goals_and_file_rules_match_ts():
    assert set(schemas.GOALS) == set(typing.get_args(schemas.GoalId))
    for gid, (label, hint) in schemas.GOALS.items():
        assert f'id: "{gid}", label: "{label}", hint: "{hint}"' in TS
    assert "50 * 1024 * 1024" in TS and schemas.MAX_SOURCE_BYTES == 50 * 1024 * 1024
    for ext in schemas.ALLOWED_EXTENSIONS:
        assert f'"{ext}"' in TS


def test_build_errors_are_plain_sentences():
    for msg in BUILD_ERRORS.values():
        assert msg.endswith(".") and "HTTP" not in msg and "Exception" not in msg
    assert build_message("gremlins") == BUILD_ERRORS["unknown"]
    assert build_message(None) is None


def test_build_tables_exist(app, db):
    names = set(inspect(db.get_bind()).get_table_names())
    assert {"dataset_builds", "build_sources", "build_chunks", "build_examples"} <= names


def test_prices():
    assert price_for("claude-haiku-5-5") == (0.10, 0.50)
    assert price_for("some-local-model") is None
    assert price_for("some-local-model", (1.0, 2.0)) == (1.0, 2.0)
    assert cost_usd((1.0, 2.0), 1_000_000, 500_000) == 2.0
    assert cost_usd(None, 10, 10) == 0.0


def test_fake_llm_returns_schema_and_cost():
    class Out(BaseModel):
        answer: str

    async def go():
        llm = FakeLlm(lambda schema, system, user: {"answer": "hi"})
        r = await llm.generate_json(system="s" * 400, user="u" * 400, schema=Out)
        assert r.parsed.answer == "hi" and r.input_tokens == 200 and r.cost_usd > 0
        llm.fail_next(LlmError("rate_limited"))
        with pytest.raises(LlmError):
            await llm.generate_json(system="s", user="u", schema=Out)
        assert len(llm.requests) == 2

    asyncio.run(go())


def test_build_out_counts_and_hides_detail(db):
    import json as _json

    from tuneflow_api.builds.views import build_out
    from tuneflow_api.models import BuildExample, BuildSource, DatasetBuild, User

    u = User(email="b@x.io", name="B", password_hash="x", role="member")
    db.add(u)
    db.commit()
    b = DatasetBuild(id="bld_t", user_id=u.id, name="n", goal="support_bot", status="reviewing",
                     error_code="llm_rate_limited", error_detail="429 from provider")
    db.add(b)
    db.add(BuildSource(id="src_t", build_id="bld_t", kind="file", name="a.pdf", status="ready", n_chars=10))
    msgs = _json.dumps([{"role": "user", "content": "q"}, {"role": "assistant", "content": "a"}])
    db.add_all([
        BuildExample(build_id="bld_t", messages_json=msgs, is_test=True),
        BuildExample(build_id="bld_t", messages_json=msgs, issues_json='["duplicate"]'),
        BuildExample(build_id="bld_t", messages_json=msgs, deleted=True),
    ])
    db.commit()
    out = build_out(db, b, is_admin=False)
    assert (out.n_examples, out.n_test, out.n_flagged) == (2, 1, 1)
    assert out.error.startswith("The AI provider is busy") and out.error_detail is None
    assert build_out(db, b, is_admin=True).error_detail == "429 from provider"
    assert out.sources[0].name == "a.pdf"

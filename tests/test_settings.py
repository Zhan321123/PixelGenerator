"""全局设置:默认值合并、清洗、上限校验。"""
import pytest

from server.core import settings as svc


def test_defaults_when_empty(db_path):
    s = svc.get(db_path)
    assert s["train_prompts"] == ["sword", "shield", "potion", "slime"]
    assert s["gen_prompts"] == []


def test_update_strips_and_persists(db_path):
    out = svc.update(db_path, ["  a ", "", "b"], [" x "])
    assert out["train_prompts"] == ["a", "b"]
    assert out["gen_prompts"] == ["x"]
    assert svc.get(db_path)["train_prompts"] == ["a", "b"]  # 落库后可回读


def test_train_prompts_over_limit(db_path):
    with pytest.raises(ValueError, match="最多"):
        svc.update(db_path, [f"p{i}" for i in range(26)], [])


def test_gen_prompts_over_limit(db_path):
    with pytest.raises(ValueError, match="最多"):
        svc.update(db_path, [], [f"p{i}" for i in range(51)])

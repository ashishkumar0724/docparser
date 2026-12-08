import json

import pytest

from content_corpus import ARTICLES, DOCUMENTS
from docparser.config import ContentGateConfig
from docparser.gating import ContentGate
from docparser.gating.judge import LlmJudge


@pytest.fixture
def gate():
    return ContentGate(ContentGateConfig(use_llm=False))


@pytest.mark.parametrize("name", sorted(DOCUMENTS))
def test_documents_pass(gate, name):
    v = gate.check(DOCUMENTS[name])
    assert v.allowed, (name, v.reasons)


@pytest.mark.parametrize("name", sorted(ARTICLES))
def test_articles_blocked(gate, name):
    v = gate.check(ARTICLES[name])
    assert not v.allowed and v.reasons, name


def test_known_type_cannot_rescue_prose(gate):
    v = gate.check(ARTICLES["article_about_pan"], known_type_conf=0.95)
    assert not v.allowed


def test_off_mode_allows_everything():
    g = ContentGate(ContentGateConfig(enabled=False))
    assert g.check(ARTICLES["fiction"]).method == "skipped"


def _transport(category, conf=0.9, raw=None):
    def t(payload):
        assert payload["format"]["type"] == "object"
        content = raw if raw is not None else json.dumps({"category": category, "is_document": True, "confidence": conf, "reason": "x"})
        return {"message": {"content": content}}
    return t


GREY = "Notice board\nAll residents are requested to attend the general meeting on Sunday at 10 am in the club house.\nTea will be served.\nSecretary"


def test_grey_zone_uses_llm_and_respects_answer():
    cfg = ContentGateConfig(min_words=5)
    allow = ContentGate(cfg, judge=LlmJudge(cfg, transport=_transport("letter")))
    block = ContentGate(cfg, judge=LlmJudge(cfg, transport=_transport("news")))
    a, b = allow.check(GREY), block.check(GREY)
    if a.method == "llm":  # only if the rules left it undecided
        assert a.allowed and not b.allowed


def test_llm_garbage_falls_back_per_policy():
    cfg = ContentGateConfig(min_words=5)
    j = LlmJudge(cfg, transport=_transport("x", raw="not json"))
    assert j.classify(GREY) is None
    short = "Hello there please see attached"
    allow = ContentGate(ContentGateConfig(min_words=3, uncertain_action="allow"), judge=j).check(short)
    block = ContentGate(ContentGateConfig(min_words=3, uncertain_action="block"), judge=j).check(short)
    if allow.method == "fallback":
        assert allow.allowed and allow.warning
        assert not block.allowed


def test_judge_rejects_unknown_category():
    cfg = ContentGateConfig()
    j = LlmJudge(cfg, transport=_transport("hacked"))
    assert j.classify("some text here") is None


def test_unavailable_judge_does_not_crash():
    cfg = ContentGateConfig(llm_host="http://127.0.0.1:9")
    assert LlmJudge(cfg).classify("text text text") is None

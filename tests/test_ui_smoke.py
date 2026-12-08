"""UI smoke test.

With Streamlit installed: runs the real app headlessly via AppTest.
Without it: runs the app against a permissive stub so typos / wrong attribute names in every render
path (ID card view, general view, failure view) are still caught.
"""
import importlib
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock

import pytest
from conftest import FakeGlm, FakeRapid, PAN_TEXT, BANK_TEXT, make_text_pdf
from docparser.pipeline import DocumentPipeline

APP = Path(__file__).resolve().parents[1] / "src" / "docparser" / "ui" / "app.py"


def _stub_streamlit() -> MagicMock:
    st = MagicMock(name="streamlit")
    st.session_state = {}
    st.file_uploader.return_value = []
    st.button.return_value = False
    st.columns.side_effect = lambda n, *a, **k: [MagicMock() for _ in range(n if isinstance(n, int) else len(n))]
    st.tabs.side_effect = lambda names: [MagicMock() for _ in names]
    st.cache_resource.side_effect = lambda *a, **k: (lambda f: f)
    st.sidebar.selectbox.return_value = "auto"
    st.sidebar.text_input.side_effect = lambda label, value="", **k: value
    st.sidebar.toggle.side_effect = lambda label, value=False, **k: value
    st.text_input.side_effect = lambda label, value="", **k: value
    st.number_input.side_effect = lambda label, mn, mx, value, **k: value
    return st


@pytest.fixture
def app(monkeypatch):
    if importlib.util.find_spec("streamlit") is not None:
        pytest.skip("real streamlit present: covered by test_real_streamlit_apptest")
    stub = _stub_streamlit()
    mod = ModuleType("streamlit")
    mod.__dict__.update({k: getattr(stub, k) for k in dir(stub) if not k.startswith("_")})
    monkeypatch.setitem(sys.modules, "streamlit", stub)
    monkeypatch.delitem(sys.modules, "docparser.ui.app", raising=False)
    import docparser.ui.app as m  # runs main(): empty-state branch
    return m, stub


def _item(res, path):
    return {"name": Path(path).name, "path": str(path), "result": res}


def test_empty_state_renders(app):
    m, st = app
    st.info.assert_called()


def test_renders_id_card_result_masked_by_default(app, tmp_path, cfg):
    m, st = app
    pipe = DocumentPipeline(cfg, fast_ocr=FakeRapid(), glm=FakeGlm())
    p = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    res = pipe.process(p)
    m.render_result(_item(res, p), reveal=False, idx=0)
    shown = str(st.dataframe.call_args_list[0])
    assert "ABCPK1234F" not in shown and "AB******4F" in shown          # masked on screen
    m.render_result(_item(res, p), reveal=True, idx=1)
    assert "ABCPK1234F" in str(st.dataframe.call_args_list[-1])


def test_renders_general_result(app, tmp_path, cfg):
    m, st = app
    pipe = DocumentPipeline(cfg, fast_ocr=FakeRapid(), glm=FakeGlm())
    p = make_text_pdf(tmp_path / "bank.pdf", BANK_TEXT)
    res = pipe.process(p)
    assert res.ok and not res.id_fields
    m.render_result(_item(res, p), reveal=False, idx=0)


def test_renders_failure(app, tmp_path, cfg):
    m, st = app
    res = DocumentPipeline(cfg, fast_ocr=FakeRapid(), glm=FakeGlm()).process(tmp_path / "nope.pdf")
    m.render_result(_item(res, tmp_path / "nope.pdf"), reveal=False, idx=0)
    st.error.assert_called()


def test_real_streamlit_apptest():
    if importlib.util.find_spec("streamlit") is None:
        pytest.skip("streamlit not installed")
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception
    assert any("Upload one or more documents" in i.value for i in at.info)

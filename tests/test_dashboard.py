from streamlit.testing.v1 import AppTest

def test_dashboard_cancel():
    app = AppTest.from_file("../app.py",default_timeout=30).run()
    assert not app.exception
    assert [m.value for m in app.metric][:4] == ["10","0","2","4"]
    app.selectbox[0].select_index(3).run()
    next(b for b in app.button if b.label=="Run agent").click().run()
    assert not app.exception
    assert app.metric[3].value=="3"
    assert any("WC11" in item.value for item in app.info)


def test_dashboard_clarifies_missing_landmark():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.text_area[0].set_value("My washing machine is not working at 2 p.m.")
    next(b for b in app.button if b.label == "Run agent").click().run()
    assert not app.exception
    assert any(m.value == "Missing Details" for m in app.metric)
    assert any(b.label == "Ask for missing details aloud" for b in app.button)
    next(t for t in app.text_input if t.label == "Repair problem").set_value("Washer not working")
    next(t for t in app.text_input if t.label == "Address landmark").set_value("Blue gate")
    next(c for c in app.checkbox if c.label == "Customer has verified these details").check()
    next(b for b in app.button if b.label == "Retry booking with clarified details").click().run()
    assert not app.exception
    assert any(m.value == "Confirmed" for m in app.metric)
    assert any("Awaiting review (0)" in item.value for item in app.subheader)


def test_dashboard_faq_shows_retrieval_method(monkeypatch):
    monkeypatch.setenv("REPAIRFLOW_RAG_MODE", "keyword")
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.text_area[0].set_value("Problem: washer leaking; landmark: blue gate; 14:00")
    next(t for t in app.text_input if t.label == "FAQ question (optional)").set_value(
        "What is the initial assessment charge?"
    )
    next(b for b in app.button if b.label == "Run agent").click().run()
    assert not app.exception
    assert any("Approved FAQ source: inspection" in item.value for item in app.caption)
    assert any(item.value == "Keyword match" for item in app.caption)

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

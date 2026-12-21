from streamlit.testing.v1 import AppTest

app = AppTest.from_file("app.py", default_timeout=30).run()
assert not app.exception and app.metric[0].value == "29,343"
app.multiselect[0].select("Hyderabad").run()
assert app.metric[0].value == "5,061"
app.multiselect[1].unselect("Night").run()
assert app.metric[0].value == "30,642"
app.chat_input[0].set_value("Which store has the lowest margin?").run()
assert not app.exception

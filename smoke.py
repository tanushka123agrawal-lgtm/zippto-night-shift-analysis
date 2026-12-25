"""Regression checks for the dashboard's public entry point."""
from streamlit.testing.v1 import AppTest

app = AppTest.from_file("app.py", default_timeout=45).run()
assert not app.exception and app.metric[0].value == "29,343"
app.chat_input[0].set_value("What is AOV?").run()
assert not app.exception
assert any("475.08" in str(m.value) for m in app.markdown)
app.multiselect[0].select("Hyderabad").run()
assert not app.exception and app.metric[0].value == "5,061"
app.multiselect[1].unselect("Night").run()
assert not app.exception and app.metric[0].value == "30,642"
app.chat_input[0].set_value("Which store has the lowest margin?").run()
assert not app.exception
# Independent filters must accept an inconsistent city/store selection without crashing.
other_city_store = next(s for s in app.multiselect[4].options if s.startswith("SBEN"))
app.multiselect[4].select(other_city_store).run()
assert not app.exception
assert any("No orders match" in str(x.value) for x in app.info)
app.multiselect[4].unselect(other_city_store).run()
assert not app.exception and app.metric[0].value == "30,642"
app.multiselect[2].select(app.multiselect[2].options[0]).run()
assert not app.exception
app.multiselect[3].select("control").run()
assert not app.exception
print("PASS: initial view, scalar and grouped questions, city and band, empty scope, week and group filters.")

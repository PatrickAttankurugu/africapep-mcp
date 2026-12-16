import pytest

from africapep_mcp.agent.heuristic import find_country, find_name, plan_first_call


@pytest.mark.parametrize("task,name", [
    ("Screen President Cyril Ramaphosa, South Africa.", "Cyril Ramaphosa"),
    ("Please vet Dr. Kwame Nkrumah (GH), born in 1909.", "Kwame Nkrumah"),
    ('Screen "Ama K. Example" against AfricaPEP.', "Ama K. Example"),
    ("Check Paul Kagame of Rwanda against the PEP list.", "Paul Kagame"),
])
def test_find_name(task, name):
    assert find_name(task) == name


def test_country_aliases():
    assert find_country("from Ivory Coast") == "CI"
    assert find_country("in South Sudan") == "SS"
    assert find_country("nothing here") is None


def test_plan_routes_to_the_right_tool():
    assert plan_first_call("Which countries are covered?").name == "list_countries"
    assert plan_first_call("Profile for wd:Q42 please").arguments == {"pep_id": "wd:Q42"}
    assert plan_first_call("Find everyone named Mensah in Ghana.").arguments == {"query": "Mensah", "country": "GH"}
    call = plan_first_call("Screen Uhuru Kenyatta in Kenya with a strict threshold of 0.9.")
    assert call.arguments == {"name": "Uhuru Kenyatta", "country": "KE", "threshold": 0.9}

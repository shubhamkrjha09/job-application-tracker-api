import pytest


@pytest.fixture
def five_apps(client):
    companies = ["Zomato", "Apple", "Microsoft", "Swiggy", "Amazon"]
    for i, name in enumerate(companies):
        client.post("/applications", json={"company": name, "role": "SDE", "applied_on": f"2026-11-0{i + 1}"})
    return companies


def test_default_page_shape(client, five_apps):
    body = client.get("/applications").json()
    assert body["total"] == 5
    assert body["limit"] == 20 and body["offset"] == 0
    assert len(body["items"]) == 5


def test_newest_first_by_default(client, five_apps):
    items = client.get("/applications").json()["items"]
    assert [i["company"] for i in items] == list(reversed(five_apps))


def test_limit_and_offset_walk_through_pages(client, five_apps):
    first = client.get("/applications", params={"limit": 2, "offset": 0}).json()
    second = client.get("/applications", params={"limit": 2, "offset": 2}).json()
    third = client.get("/applications", params={"limit": 2, "offset": 4}).json()
    seen = [i["id"] for page in (first, second, third) for i in page["items"]]
    assert len(seen) == 5 and len(set(seen)) == 5  # no duplicates, nothing skipped
    assert first["total"] == second["total"] == 5


def test_sort_by_company(client, five_apps):
    items = client.get("/applications", params={"sort": "company"}).json()["items"]
    assert [i["company"] for i in items] == sorted(five_apps)


def test_sort_by_applied_on_descending(client, five_apps):
    items = client.get("/applications", params={"sort": "-applied_on"}).json()["items"]
    assert items[0]["applied_on"] == "2026-11-05"


def test_company_search_is_case_insensitive(client, five_apps):
    body = client.get("/applications", params={"company": "SWIG"}).json()
    assert body["total"] == 1 and body["items"][0]["company"] == "Swiggy"


def test_total_counts_matches_not_page(client, five_apps):
    body = client.get("/applications", params={"company": "a", "limit": 1}).json()
    # "a" matches Zomato, Apple and Amazon (case-insensitive); total counts all of them, not just this page.
    assert body["total"] == 3
    assert len(body["items"]) == 1


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"sort": "salary"}])
def test_invalid_paging_params_are_422(client, params):
    assert client.get("/applications", params=params).status_code == 422

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given, settings, strategies as st

import main
from main import app

client = TestClient(app)

URL = "/posts"


def show(method, url, expected_status, actual_status, expected_body=None, actual_body=None):
	"""Print expected vs actual results for one request."""
	print(f"\n  {method} {url}")
	print(f"    expected status: {expected_status}")
	print(f"    actual status:   {actual_status}")
	if expected_body is not None:
		print(f"    expected body:   {expected_body}")
		print(f"    actual body:     {actual_body}")


@pytest.fixture(autouse=True)
def reset_storage():
	"""Start every test with no posts and ids counting from 1."""
	main.posts.clear()
	main.next_id = 1


VALID_POST = {
	"title": "My First Blog Post",
	"content": "This is the content of my first blog post.",
	"category": "Technology",
	"tags": ["Tech", "Programming"],
}


def user_fields(body):
	"""The fields the client sent, without the server-generated ones."""
	return {key: body[key] for key in VALID_POST}


def error_fields(response):
	"""Names of the fields a 400 validation error complains about.

	Each error's "loc" looks like ["body", "title"] or ["body", "tags", 1].
	"""
	return {error["loc"][1] for error in response.json()["detail"]}


# ---------- POST /posts ----------


def test_create_post():
	response = client.post(URL, json=VALID_POST)
	body = response.json()
	show("POST", URL, 201, response.status_code, VALID_POST, body)
	assert response.status_code == 201
	assert user_fields(body) == VALID_POST
	assert body["id"] == 1


def test_create_post_sets_timestamps():
	body = client.post(URL, json=VALID_POST).json()
	created_at = datetime.fromisoformat(body["created_at"])
	updated_at = datetime.fromisoformat(body["updated_at"])
	show("POST", URL, "created_at == updated_at", f"{created_at} / {updated_at}")
	assert created_at == updated_at


@pytest.mark.parametrize("field", ["created_at", "updated_at"])
def test_create_post_timestamp_is_utc(field):
	body = client.post(URL, json=VALID_POST).json()
	raw = body[field]
	parsed = datetime.fromisoformat(raw)
	show("POST", f"{URL} ({field})", "ends with Z, offset 0:00:00", f"{raw}, offset {parsed.utcoffset()}")
	assert raw.endswith("Z")                  # serialized as UTC
	assert parsed.tzinfo is not None          # has a timezone at all
	assert parsed.utcoffset() == timedelta(0) # and that timezone is UTC


def test_create_post_timestamp_is_current():
	before = datetime.now(timezone.utc)
	body = client.post(URL, json=VALID_POST).json()
	after = datetime.now(timezone.utc)
	created_at = datetime.fromisoformat(body["created_at"])
	show("POST", URL, f"between {before} and {after}", str(created_at))
	# If the server used local time labeled as UTC, this would be off by hours
	assert before - timedelta(seconds=1) <= created_at <= after + timedelta(seconds=1)


def test_create_post_ids_increase():
	first = client.post(URL, json=VALID_POST).json()
	second = client.post(URL, json=VALID_POST).json()
	show("POST", URL, "ids 1, 2", f"ids {first['id']}, {second['id']}")
	assert first["id"] == 1
	assert second["id"] == 2


def test_create_post_is_stored():
	body = client.post(URL, json=VALID_POST).json()
	stored = main.posts[body["id"]].model_dump(mode="json")
	show("POST", f"{URL} (stored vs response)", "-", "-", body, stored)
	assert stored == body


def test_create_post_with_single_tag():
	post = {**VALID_POST, "tags": ["Tech"]}
	response = client.post(URL, json=post)
	body = response.json()
	show("POST", URL, 201, response.status_code, post, body)
	assert response.status_code == 201
	assert user_fields(body) == post


def test_create_post_trims_whitespace():
	post = {**VALID_POST, "title": "  Padded Title  ", "tags": ["  Tech  "]}
	expected = {**VALID_POST, "title": "Padded Title", "tags": ["Tech"]}
	response = client.post(URL, json=post)
	body = response.json()
	show("POST", f"{URL} (padded values)", 201, response.status_code, expected, user_fields(body))
	assert response.status_code == 201
	assert user_fields(body) == expected


@pytest.mark.parametrize("missing_field", ["title", "content", "category", "tags"])
def test_create_post_missing_field(missing_field):
	post = {k: v for k, v in VALID_POST.items() if k != missing_field}
	response = client.post(URL, json=post)
	show("POST", f"{URL} (without {missing_field})", 400, response.status_code, {missing_field}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {missing_field}
	assert main.posts == {}  # nothing saved


@pytest.mark.parametrize("blank_value", ["", "   "])
@pytest.mark.parametrize("blank_field", ["title", "content", "category"])
def test_create_post_blank_field(blank_field, blank_value):
	post = {**VALID_POST, blank_field: blank_value}
	response = client.post(URL, json=post)
	show("POST", f"{URL} ({blank_field}={blank_value!r})", 400, response.status_code, {blank_field}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {blank_field}
	assert main.posts == {}  # nothing saved


@pytest.mark.parametrize("tags", [[], ["Tech", "   "], [""]])
def test_create_post_bad_tags(tags):
	post = {**VALID_POST, "tags": tags}
	response = client.post(URL, json=post)
	show("POST", f"{URL} (tags={tags})", 400, response.status_code, {"tags"}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {"tags"}
	assert main.posts == {}


def test_create_post_lists_every_blank_field():
	post = {**VALID_POST, "title": "   ", "category": "   ", "tags": ["   "]}
	response = client.post(URL, json=post)
	show("POST", f"{URL} (several blank fields)", 400, response.status_code, {"title", "category", "tags"}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {"title", "category", "tags"}


@pytest.mark.parametrize(
	"field, bad_value",
	[
		("title", 123),
		("content", ["not", "a", "string"]),
		("tags", "Tech"),     # a string, not a list
		("tags", [1, 2]),     # a list, but not of strings
	],
)
def test_create_post_wrong_type(field, bad_value):
	post = {**VALID_POST, field: bad_value}
	response = client.post(URL, json=post)
	show("POST", f"{URL} ({field}={bad_value!r})", 400, response.status_code, {field}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {field}
	assert main.posts == {}


def test_create_post_rejects_form_data():
	# The endpoint reads a JSON body, so form data is a bad request
	response = client.post(URL, data=VALID_POST)
	show("POST", f"{URL} (form data)", 400, response.status_code)
	assert response.status_code == 400
	assert main.posts == {}


def test_create_post_ignores_client_id_and_timestamps():
	# id, created_at and updated_at are set by the server, never by the client
	post = {**VALID_POST, "id": 999, "created_at": "2000-01-01T00:00:00Z"}
	body = client.post(URL, json=post).json()
	show("POST", f"{URL} (client sends id)", "id 1, current created_at", f"id {body['id']}, {body['created_at']}")
	assert body["id"] == 1
	assert not body["created_at"].startswith("2000")


# ---------- GET /posts/{post_id} ----------


def test_get_post():
	created = client.post(URL, json=VALID_POST).json()
	url = f"/posts/{created['id']}"
	response = client.get(url)
	show("GET", url, 200, response.status_code, created, response.json())
	assert response.status_code == 200
	assert response.json() == created  # same id, fields and timestamps


def test_get_post_returns_the_right_one():
	first = client.post(URL, json=VALID_POST).json()
	second = client.post(URL, json={**VALID_POST, "title": "Second Post"}).json()
	for expected in (first, second):
		url = f"/posts/{expected['id']}"
		response = client.get(url)
		show("GET", url, 200, response.status_code, expected, response.json())
		assert response.status_code == 200
		assert response.json() == expected


def test_get_post_not_found():
	url = "/posts/999"
	response = client.get(url)
	expected_body = {"detail": "Post not found"}
	show("GET", url, 404, response.status_code, expected_body, response.json())
	assert response.status_code == 404
	assert response.json() == expected_body


def test_get_post_rejects_non_integer_id():
	url = "/posts/abc"
	response = client.get(url)
	show("GET", url, 400, response.status_code, {"post_id"}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {"post_id"}


# ---------- GET /posts ----------


def test_get_all_posts_empty():
	response = client.get("/posts")
	show("GET", "/posts", 200, response.status_code, [], response.json())
	assert response.status_code == 200
	assert response.json() == []


def test_get_all_posts():
	first = client.post(URL, json=VALID_POST).json()
	second = client.post(URL, json={**VALID_POST, "title": "Second Post"}).json()
	response = client.get("/posts")
	expected = [first, second]
	show("GET", "/posts", 200, response.status_code, expected, response.json())
	assert response.status_code == 200
	assert response.json() == expected  # every post, oldest first


def test_get_all_posts_matches_single_get():
	client.post(URL, json=VALID_POST)
	client.post(URL, json={**VALID_POST, "title": "Second Post"})
	all_posts = client.get("/posts").json()
	for post in all_posts:
		single = client.get(f"/posts/{post['id']}").json()
		show("GET", f"/posts/{post['id']}", "same as in /posts", "-", post, single)
		assert single == post


# ---------- GET /posts?q=... (search) ----------


SEARCH_POSTS = [
	{"title": "Learning Python", "content": "Lists and dicts", "category": "Programming", "tags": ["Beginner"]},
	{"title": "My Garden", "content": "Tomatoes grew well this year", "category": "Hobbies", "tags": ["Outdoors"]},
	{"title": "Travel Diary", "content": "A week in Japan", "category": "Travel", "tags": ["Asia", "Food"]},
]


@pytest.fixture
def search_posts():
	"""Create the three SEARCH_POSTS and return them as the API returned them."""
	return [client.post(URL, json=post).json() for post in SEARCH_POSTS]


def titles(posts_list):
	return [post["title"] for post in posts_list]


def search(q):
	url = f"/posts?q={q}"
	response = client.get(url)
	return url, response


@pytest.mark.usefixtures("search_posts")
@pytest.mark.parametrize(
	"q, expected_titles",
	[
		("Python", ["Learning Python"]),         # title
		("tomatoes", ["My Garden"]),             # content
		("travel", ["Travel Diary"]),            # category (and title)
		("Programming", ["Learning Python"]),    # category only
		("outdoors", ["My Garden"]),             # tag
		("food", ["Travel Diary"]),              # second tag
	],
)
def test_search_by_field(q, expected_titles):
	url, response = search(q)
	show("GET", url, 200, response.status_code, expected_titles, titles(response.json()))
	assert response.status_code == 200
	assert titles(response.json()) == expected_titles


@pytest.mark.usefixtures("search_posts")
@pytest.mark.parametrize("q", ["python", "PYTHON", "PyThOn"])
def test_search_is_case_insensitive(q):
	url, response = search(q)
	show("GET", url, 200, response.status_code, ["Learning Python"], titles(response.json()))
	assert titles(response.json()) == ["Learning Python"]


@pytest.mark.usefixtures("search_posts")
def test_search_partial_match():
	url, response = search("gard")
	show("GET", url, 200, response.status_code, ["My Garden"], titles(response.json()))
	assert titles(response.json()) == ["My Garden"]


def test_search_multiple_matches(search_posts):
	# "a" appears in all three posts; results keep creation order
	url, response = search("a")
	expected = titles(search_posts)
	show("GET", url, 200, response.status_code, expected, titles(response.json()))
	assert titles(response.json()) == expected


def test_search_returns_full_posts(search_posts):
	url, response = search("japan")
	show("GET", url, 200, response.status_code, [search_posts[2]], response.json())
	assert response.json() == [search_posts[2]]


@pytest.mark.usefixtures("search_posts")
def test_search_no_matches():
	url, response = search("zzzz")
	show("GET", url, 200, response.status_code, [], response.json())
	assert response.status_code == 200
	assert response.json() == []


def test_no_search_returns_everything(search_posts):
	response = client.get("/posts")
	show("GET", "/posts", 200, response.status_code, titles(search_posts), titles(response.json()))
	assert response.json() == search_posts


# ---------- PUT /posts/{post_id} ----------


EDITED_POST = {
	"title": "My Updated Blog Post",
	"content": "This is the updated content of my first blog post.",
	"category": "Programming",
	"tags": ["Python", "FastAPI"],
}


def edit_url(post_id):
	return f"/posts/{post_id}"


def test_edit_post():
	created = client.post(URL, json=VALID_POST).json()
	url = edit_url(created["id"])
	response = client.put(url, json=EDITED_POST)
	body = response.json()
	show("PUT", url, 200, response.status_code, EDITED_POST, body)
	assert response.status_code == 200
	assert user_fields(body) == EDITED_POST


def test_edit_post_keeps_id_and_created_at():
	created = client.post(URL, json=VALID_POST).json()
	url = edit_url(created["id"])
	body = client.put(url, json=EDITED_POST).json()
	show("PUT", url, "same id and created_at", "-", {k: created[k] for k in ("id", "created_at")}, {k: body[k] for k in ("id", "created_at")})
	assert body["id"] == created["id"]
	assert body["created_at"] == created["created_at"]


def test_edit_post_changes_updated_at():
	created = client.post(URL, json=VALID_POST).json()
	before_edit = datetime.now(timezone.utc)
	url = edit_url(created["id"])
	body = client.put(url, json=EDITED_POST).json()
	created_at = datetime.fromisoformat(body["created_at"])
	updated_at = datetime.fromisoformat(body["updated_at"])
	show("PUT", url, f"created_at <= {before_edit} <= updated_at", f"{created_at} / {updated_at}")
	assert created_at <= before_edit <= updated_at
	assert body["updated_at"].endswith("Z")  # still UTC


def test_edit_post_is_stored():
	created = client.post(URL, json=VALID_POST).json()
	edited = client.put(edit_url(created["id"]), json=EDITED_POST).json()
	url = f"/posts/{created['id']}"
	fetched = client.get(url).json()
	show("GET", f"{url} (after edit)", "-", "-", edited, fetched)
	assert fetched == edited


def test_edit_post_leaves_other_posts_alone():
	first = client.post(URL, json=VALID_POST).json()
	second = client.post(URL, json={**VALID_POST, "title": "Second Post"}).json()
	client.put(edit_url(first["id"]), json=EDITED_POST)
	url = f"/posts/{second['id']}"
	fetched = client.get(url).json()
	show("GET", f"{url} (other post)", "-", "-", second, fetched)
	assert fetched == second


def test_edit_post_not_found():
	url = edit_url(999)
	response = client.put(url, json=EDITED_POST)
	expected_body = {"detail": "Post not found"}
	show("PUT", url, 404, response.status_code, expected_body, response.json())
	assert response.status_code == 404
	assert response.json() == expected_body


def test_edit_post_blank_field_changes_nothing():
	created = client.post(URL, json=VALID_POST).json()
	url = edit_url(created["id"])
	response = client.put(url, json={**EDITED_POST, "title": "   "})
	show("PUT", f"{url} (blank title)", 400, response.status_code, {"title"}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {"title"}
	assert client.get(f"/posts/{created['id']}").json() == created  # unchanged


@pytest.mark.parametrize("missing_field", ["title", "content", "category", "tags"])
def test_edit_post_missing_field(missing_field):
	created = client.post(URL, json=VALID_POST).json()
	url = edit_url(created["id"])
	post = {k: v for k, v in EDITED_POST.items() if k != missing_field}
	response = client.put(url, json=post)
	show("PUT", f"{url} (without {missing_field})", 400, response.status_code, {missing_field}, error_fields(response))
	assert response.status_code == 400
	assert error_fields(response) == {missing_field}
	assert client.get(f"/posts/{created['id']}").json() == created  # unchanged


# ---------- DELETE /posts/{post_id} ----------


def test_delete_post():
	created = client.post(URL, json=VALID_POST).json()
	url = f"/posts/{created['id']}"
	response = client.delete(url)
	show("DELETE", url, 204, response.status_code, "(empty)", response.text or "(empty)")
	assert response.status_code == 204
	assert response.text == ""  # 204 means no body


def test_delete_post_is_gone():
	created = client.post(URL, json=VALID_POST).json()
	url = f"/posts/{created['id']}"
	client.delete(url)
	response = client.get(url)
	show("GET", f"{url} (after delete)", 404, response.status_code)
	assert response.status_code == 404
	assert client.get("/posts").json() == []


def test_delete_post_leaves_other_posts_alone():
	first = client.post(URL, json=VALID_POST).json()
	second = client.post(URL, json={**VALID_POST, "title": "Second Post"}).json()
	client.delete(f"/posts/{first['id']}")
	remaining = client.get("/posts").json()
	show("GET", "/posts (after deleting first)", "-", "-", [second], remaining)
	assert remaining == [second]


def test_delete_post_not_found():
	url = "/posts/999"
	response = client.delete(url)
	expected_body = {"detail": "Post not found"}
	show("DELETE", url, 404, response.status_code, expected_body, response.json())
	assert response.status_code == 404
	assert response.json() == expected_body


def test_delete_post_twice():
	created = client.post(URL, json=VALID_POST).json()
	url = f"/posts/{created['id']}"
	client.delete(url)
	response = client.delete(url)
	show("DELETE", f"{url} (second time)", 404, response.status_code)
	assert response.status_code == 404


def test_delete_does_not_reuse_ids():
	first = client.post(URL, json=VALID_POST).json()
	client.delete(f"/posts/{first['id']}")
	second = client.post(URL, json=VALID_POST).json()
	show("POST", f"{URL} (after delete)", "new id 2", f"id {second['id']}")
	assert second["id"] == 2  # ids are never reused


# ---------- Hypothesis: random posts ----------


# Random text with no whitespace or control characters, so the model's
# whitespace trimming doesn't change it (trimming is tested above).
text = st.text(
	alphabet=st.characters(blacklist_categories=("Cs", "Cc", "Zs", "Zl", "Zp")),
	min_size=1,
)


# The reset fixture runs once per test, not once per Hypothesis example,
# so this test doesn't rely on specific ids.
@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
	title=text,
	content=text,
	category=text,
	tags=st.lists(text, min_size=1, max_size=5),
)
def test_create_post_any_values(title, content, category, tags):
	post = {"title": title, "content": content, "category": category, "tags": tags}
	response = client.post(URL, json=post)
	body = response.json()
	show("POST", URL, 201, response.status_code, post, body)
	assert response.status_code == 201
	assert user_fields(body) == post
	assert isinstance(body["id"], int)

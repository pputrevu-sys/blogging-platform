import string

import pytest
from fastapi.testclient import TestClient
from hypothesis import assume, given, strategies as st

from main import ModelName, app

client = TestClient(app)


def show(url, expected_status, actual_status, expected_body=None, actual_body=None):
	"""Print expected vs actual results for one request."""
	print(f"\n  GET {url}")
	print(f"    expected status: {expected_status}")
	print(f"    actual status:   {actual_status}")
	if expected_body is not None:
		print(f"    expected body:   {expected_body}")
		print(f"    actual body:     {actual_body}")


@pytest.mark.parametrize(
	"model_name, message",
	[
		("alexnet", "Deep Learning FTW!"),
		("lenet", "LeCNN all the images"),
		("resnet", "Have some residuals"),
	],
)
def test_get_model_valid(model_name, message):
	url = f"/models/{model_name}"
	expected_body = {"model_name": model_name, "message": message}
	response = client.get(url)
	show(url, 200, response.status_code, expected_body, response.json())
	assert response.status_code == 200
	assert response.json() == expected_body


@given(st.text(alphabet=string.ascii_letters + string.digits, min_size=1))
def test_get_model_rejects_unknown_model(model_name):
	assume(model_name not in {m.value for m in ModelName})
	url = f"/models/{model_name}"
	response = client.get(url)
	show(url, 422, response.status_code)
	assert response.status_code == 422


def test_get_model_requires_model_name():
	url = "/models/"
	response = client.get(url)
	show(url, 404, response.status_code)
	assert response.status_code == 404


@pytest.mark.parametrize(
	"file_path",
	[
		"myfile.txt",                 # single file
		"home/johndoe/myfile.txt",    # nested folders
		"/home/johndoe/myfile.txt",   # absolute path (URL becomes /files//home/...)
	],
)
def test_read_file(file_path):
	url = f"/files/{file_path}"
	expected_body = {"file_path": file_path}
	response = client.get(url)
	show(url, 200, response.status_code, expected_body, response.json())
	assert response.status_code == 200
	assert response.json() == expected_body


# One path segment: letters, digits, "-", "_" and "." (but not "." or ".." alone)
segment = st.text(alphabet=string.ascii_letters + string.digits + "-_.", min_size=1).filter(
	lambda s: s not in {".", ".."}
)


@given(st.lists(segment, min_size=1, max_size=5))
def test_read_file_any_nested_path(segments):
	file_path = "/".join(segments)
	url = f"/files/{file_path}"
	expected_body = {"file_path": file_path}
	response = client.get(url)
	show(url, 200, response.status_code, expected_body, response.json())
	assert response.status_code == 200
	assert response.json() == expected_body

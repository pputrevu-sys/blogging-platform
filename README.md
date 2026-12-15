# Blogging Platform API

A RESTful API for a personal blogging platform, built with FastAPI. It supports creating, reading, updating, deleting and searching blog posts.

Project from roadmap.sh: https://roadmap.sh/projects/blogging-platform-api

## Features

- Full CRUD for blog posts
- Search posts by a term across title, content, category and tags (case-insensitive)
- Validation with Pydantic: required fields, correct types, no blank values, whitespace trimmed
- Consistent errors: `400` for invalid requests, `404` for missing posts
- Server-managed `id`, `created_at` and `updated_at` (UTC)
- Interactive API docs at `/docs`
- 68 automated tests with pytest, including property-based tests with Hypothesis
- GitHub Actions runs the tests on every push

## Tech stack

- Python 3.12+
- [FastAPI](https://fastapi.tiangolo.com/) and [Pydantic](https://docs.pydantic.dev/)
- [uv](https://docs.astral.sh/uv/) for dependencies
- [pytest](https://docs.pytest.org/) and [Hypothesis](https://hypothesis.readthedocs.io/) for testing

## Getting started

```bash
# Install dependencies
uv sync

# Run the server (reloads on save)
uv run fastapi dev main.py
```

The API runs at http://127.0.0.1:8000, and the interactive docs are at http://127.0.0.1:8000/docs.

## Endpoints

| Method | Endpoint | Description | Success |
|---|---|---|---|
| `POST` | `/posts` | Create a post | `201 Created` |
| `GET` | `/posts` | List all posts | `200 OK` |
| `GET` | `/posts?q=term` | Search posts | `200 OK` |
| `GET` | `/posts/{post_id}` | Get one post | `200 OK` |
| `PUT` | `/posts/{post_id}` | Replace a post | `200 OK` |
| `DELETE` | `/posts/{post_id}` | Delete a post | `204 No Content` |

### Create a post

```http
POST /posts
Content-Type: application/json

{
  "title": "My First Blog Post",
  "content": "This is the content of my first blog post.",
  "category": "Technology",
  "tags": ["Tech", "Programming"]
}
```

Response `201 Created`:

```json
{
  "title": "My First Blog Post",
  "content": "This is the content of my first blog post.",
  "category": "Technology",
  "tags": ["Tech", "Programming"],
  "id": 1,
  "created_at": "2026-12-15T12:00:00Z",
  "updated_at": "2026-12-15T12:00:00Z"
}
```

### Update a post

`PUT /posts/1` with the same body shape as create. Returns the updated post. `id` and `created_at` stay the same, and `updated_at` is set to the current time.

### Delete a post

`DELETE /posts/1` returns `204 No Content` with an empty body.

### Search posts

`GET /posts?q=tech` returns every post whose title, content, category or any tag contains "tech" (case-insensitive). With no matches it returns an empty list.

## Validation and errors

All four fields (`title`, `content`, `category`, `tags`) are required. Text fields can't be blank, and `tags` must be a non-empty list of non-blank strings. Leading and trailing whitespace is trimmed.

| Situation | Status | Body |
|---|---|---|
| Missing, blank or wrong-type field | `400 Bad Request` | `{"detail": [ ...Pydantic errors... ]}` |
| Post doesn't exist | `404 Not Found` | `{"detail": "Post not found"}` |

## Running tests

```bash
# Run all tests
uv run pytest

# Show each test with expected vs. actual output
uv run pytest -v -s

# Rerun tests automatically on save
uv run ptw . --now
```

## Notes

Posts are stored in memory, so they're cleared when the server restarts. A database (for example, SQLite with SQLModel) would be the next step.

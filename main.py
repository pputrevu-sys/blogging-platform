from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated
from fastapi import FastAPI, status, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from datetime import datetime, timezone

NonBlankStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

class CreateBlogPost(BaseModel):
	title: NonBlankStr
	content: NonBlankStr
	category: NonBlankStr
	tags: Annotated[list[NonBlankStr], Field(min_length=1)]

class BlogPost(CreateBlogPost):
	id: int
	created_at: datetime
	updated_at: datetime

app = FastAPI()


posts: dict[int, BlogPost] = {}
next_id = 1

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=400, content={"detail": jsonable_encoder(exc.errors())})

@app.post("/posts", status_code=status.HTTP_201_CREATED)
async def create_post(data: CreateBlogPost):
	global next_id
	now = datetime.now(timezone.utc)
	post = BlogPost(id=next_id, **data.model_dump(), created_at=now, updated_at=now)
	posts[next_id] = post
	next_id += 1
	return post

@app.get("/posts/{post_id}")
async def get_post(post_id: int):
	if post_id not in posts:
		raise HTTPException(status_code=404, detail="Post not found")
	return posts[post_id]

@app.get("/posts")
async def get_all_posts(q: str | None = None):
	if q is None:
		return list(posts.values())

	q = q.lower()
	return [
		post for post in posts.values()
		if q in post.title.lower()
		or q in post.content.lower()
		or q in post.category.lower()
		or any(q in tag.lower() for tag in post.tags)
	]

@app.put("/posts/{post_id}")
async def edit_post(post_id: int, data: CreateBlogPost):
	existing = posts.get(post_id)
	if existing is None:
		raise HTTPException(status_code=404, detail="Post not found")
	updated = BlogPost(
		id=existing.id,
		**data.model_dump(),
		created_at = existing.created_at,
		updated_at = datetime.now(timezone.utc),
	)
	posts[post_id] = updated
	return updated

@app.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(post_id: int):
	existing = posts.get(post_id)
	if existing is None:
		raise HTTPException(status_code=404, detail="Post not found")
	del posts[post_id]

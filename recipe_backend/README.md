# Recipe Hub Backend (FastAPI)

This is the backend service for the Recipe Hub application. It provides:
- User authentication (register, login, get current user)
- Recipe CRUD (create, list, get, update, delete)
- Search recipes (by text and tags) with pagination
- Favorites management (add, remove, list)
- OpenAPI docs at `/docs` and `/openapi.json`

Note: This implementation uses in-memory storage for demonstration. Replace services with a database-backed repository for production.

## Quick Start

1. Create a virtual environment and install dependencies:
   ```
   python -m venv .venv
   source .venv/bin/activate  # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Copy environment example and adjust values:
   ```
   cp .env.example .env
   # edit .env to set CORS origins and (future) DATABASE_URL
   ```

3. Run the server:
   ```
   uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000
   ```

4. Explore the API:
   - Swagger UI: http://localhost:8000/docs
   - OpenAPI JSON: http://localhost:8000/openapi.json

## API Overview

- `GET /` Health check
- `POST /auth/register` Register user (returns bearer token)
- `POST /auth/login` Login (returns bearer token)
- `GET /auth/me` Current user (requires Authorization: Bearer <token>)
- `POST /recipes` Create recipe (auth required)
- `GET /recipes` List recipes (public)
- `GET /recipes/search` Search recipes (public)
- `GET /recipes/{id}` Get a recipe (public)
- `PATCH /recipes/{id}` Update a recipe (owner only)
- `DELETE /recipes/{id}` Delete a recipe (owner only)
- `GET /favorites` List favorites (auth required)
- `POST /favorites/{id}` Add favorite (auth required)
- `DELETE /favorites/{id}` Remove favorite (auth required)

## Environment Variables

See `.env.example` for all variables:
- `APP_NAME`, `APP_DESCRIPTION`, `APP_VERSION`
- `CORS_ALLOW_ORIGINS` – CSV of allowed origins
- `ACCESS_TOKEN_EXPIRE_MINUTES` – token lifetime in minutes
- `DATABASE_URL` – placeholder for future DB integration

## Future Database Integration

Replace the in-memory stores in `src/api/main.py` with DB repositories:
- Use `DATABASE_URL` from `.env`
- Add SQLAlchemy models and alembic migrations
- Hash and salt passwords (e.g., bcrypt via passlib)
- Use JWT tokens with a secret key from env instead of in-memory opaque tokens
- Update services to operate via the repositories

## Regenerate OpenAPI

To regenerate `interfaces/openapi.json` from the running app:
```
python -m src.api.generate_openapi
```
This will write the schema to `recipe_backend/interfaces/openapi.json`.

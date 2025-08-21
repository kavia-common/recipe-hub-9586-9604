# recipe-hub-9586-9604

This workspace contains the Recipe Hub Backend.

- Backend (FastAPI): `recipe_backend/`
  - Start: `uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000` (run inside `recipe_backend`)
  - Docs: `http://localhost:8000/docs`
  - OpenAPI: `http://localhost:8000/openapi.json`

The backend currently uses in-memory storage and is ready to be integrated with a future database using the `DATABASE_URL` environment variable.
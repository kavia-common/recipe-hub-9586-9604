import os
from typing import List, Optional, Dict

from fastapi import FastAPI, Depends, HTTPException, status, Body, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, EmailStr
from datetime import datetime, timedelta, timezone
import secrets

# ------------------------------------------------------------------------------
# Configuration
# ------------------------------------------------------------------------------

class Settings(BaseModel):
    """App settings loaded from environment variables."""
    app_name: str = "Recipe Hub Backend"
    app_description: str = (
        "Backend API for Recipe Hub. Provides user authentication, recipe CRUD, "
        "search and favorites management. DB layer is abstracted via service placeholders."
    )
    app_version: str = "0.1.0"
    cors_allow_origins: List[str] = Field(default_factory=lambda: ["*"])
    # Token configuration
    access_token_expire_minutes: int = 60 * 24
    # FUTURE_DB placeholders (do not hardcode; to be provided via .env when DB exists)
    db_url: Optional[str] = None

    @staticmethod
    def from_env() -> "Settings":
        origins = os.getenv("CORS_ALLOW_ORIGINS", "*")
        origins_list = [o.strip() for o in origins.split(",")] if origins else ["*"]
        return Settings(
            app_name=os.getenv("APP_NAME", "Recipe Hub Backend"),
            app_description=os.getenv(
                "APP_DESCRIPTION",
                "Backend API for Recipe Hub. Provides user authentication, recipe CRUD, search and favorites management.",
            ),
            app_version=os.getenv("APP_VERSION", "0.1.0"),
            cors_allow_origins=origins_list if origins_list != [""] else ["*"],
            access_token_expire_minutes=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440")),
            db_url=os.getenv("DATABASE_URL"),
        )

settings = Settings.from_env()

# ------------------------------------------------------------------------------
# In-Memory "Database" and Services (placeholders for future DB integration)
# ------------------------------------------------------------------------------

class User(BaseModel):
    id: str
    email: EmailStr
    full_name: Optional[str] = None
    # NOTE: For demo purposes only; do NOT store plaintext passwords in production
    password: str

class UserCreate(BaseModel):
    email: EmailStr = Field(..., description="User email address")
    password: str = Field(..., min_length=6, description="Plaintext password for demo only")
    full_name: Optional[str] = Field(None, description="User full name")

class TokenPayload(BaseModel):
    sub: str = Field(..., description="User ID")
    exp: int = Field(..., description="Expiry as epoch seconds")

class TokenResponse(BaseModel):
    access_token: str = Field(..., description="Opaque access token")
    token_type: str = Field(..., description="Token type, always 'bearer'")

class LoginRequest(BaseModel):
    email: EmailStr = Field(..., description="Login email")
    password: str = Field(..., description="Login password")

class Ingredient(BaseModel):
    name: str = Field(..., description="Name of the ingredient")
    quantity: Optional[str] = Field(None, description="Human readable quantity")

class RecipeBase(BaseModel):
    title: str = Field(..., description="Recipe title")
    description: Optional[str] = Field(None, description="Recipe description")
    ingredients: List[Ingredient] = Field(default_factory=list, description="List of ingredients")
    instructions: List[str] = Field(default_factory=list, description="Step-by-step instructions")
    tags: List[str] = Field(default_factory=list, description="Tags to categorize recipes")

class RecipeCreate(RecipeBase):
    pass

class RecipeUpdate(BaseModel):
    title: Optional[str] = Field(None, description="Recipe title")
    description: Optional[str] = Field(None, description="Recipe description")
    ingredients: Optional[List[Ingredient]] = Field(None, description="List of ingredients")
    instructions: Optional[List[str]] = Field(None, description="Step-by-step instructions")
    tags: Optional[List[str]] = Field(None, description="Tags to categorize recipes")

class Recipe(RecipeBase):
    id: str = Field(..., description="Recipe identifier")
    owner_id: str = Field(..., description="User id who created the recipe")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class RecipeListResponse(BaseModel):
    total: int
    items: List[Recipe]

class FavoriteResponse(BaseModel):
    user_id: str
    recipe_ids: List[str]

# Simulated stores
_USERS: Dict[str, User] = {}
_USERS_BY_EMAIL: Dict[str, str] = {}
_RECIPES: Dict[str, Recipe] = {}
_FAVORITES: Dict[str, List[str]] = {}

# Token store: token -> payload
_TOKENS: Dict[str, TokenPayload] = {}

# ------------------------------------------------------------------------------
# Security
# ------------------------------------------------------------------------------

bearer_scheme = HTTPBearer(auto_error=False)

def _epoch(dt: datetime) -> int:
    return int(dt.timestamp())

def _now() -> datetime:
    return datetime.now(timezone.utc)

def _new_id(prefix: str) -> str:
    # A simple unique id generator
    return f"{prefix}_{secrets.token_urlsafe(8)}"

def create_access_token(user_id: str, expires_delta: Optional[timedelta] = None) -> str:
    exp = _now() + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    token = secrets.token_urlsafe(32)
    _TOKENS[token] = TokenPayload(sub=user_id, exp=_epoch(exp))
    return token

def _validate_token(token: str) -> TokenPayload:
    payload = _TOKENS.get(token)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    if payload.exp < _epoch(_now()):
        # Token expired - remove and deny
        _TOKENS.pop(token, None)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    return payload

# PUBLIC_INTERFACE
def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)) -> User:
    """Retrieve the current user from a bearer token."""
    if not credentials or not credentials.scheme.lower() == "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing or invalid authorization")

    token = credentials.credentials
    payload = _validate_token(token)
    user = _USERS.get(payload.sub)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user

# ------------------------------------------------------------------------------
# Services (abstracting future DB ops)
# ------------------------------------------------------------------------------

class UserService:
    """User service with in-memory storage. Replace with DB-backed implementation later."""

    @staticmethod
    def create_user(data: UserCreate) -> User:
        if data.email.lower() in _USERS_BY_EMAIL:
            raise HTTPException(status_code=400, detail="Email already registered")
        user_id = _new_id("usr")
        user = User(id=user_id, email=data.email.lower(), full_name=data.full_name, password=data.password)
        _USERS[user_id] = user
        _USERS_BY_EMAIL[user.email] = user_id
        _FAVORITES[user_id] = []
        return user

    @staticmethod
    def authenticate(email: str, password: str) -> User:
        uid = _USERS_BY_EMAIL.get(email.lower())
        if not uid:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        user = _USERS[uid]
        if user.password != password:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        return user

class RecipeService:
    """Recipe service with in-memory storage."""

    @staticmethod
    def create(owner_id: str, data: RecipeCreate) -> Recipe:
        rid = _new_id("rcp")
        now = _now()
        recipe = Recipe(
            id=rid,
            owner_id=owner_id,
            title=data.title,
            description=data.description,
            ingredients=data.ingredients,
            instructions=data.instructions,
            tags=[t.lower() for t in data.tags],
            created_at=now,
            updated_at=now,
        )
        _RECIPES[rid] = recipe
        return recipe

    @staticmethod
    def get(recipe_id: str) -> Recipe:
        recipe = _RECIPES.get(recipe_id)
        if not recipe:
            raise HTTPException(status_code=404, detail="Recipe not found")
        return recipe

    @staticmethod
    def update(recipe_id: str, actor_id: str, patch: RecipeUpdate) -> Recipe:
        recipe = RecipeService.get(recipe_id)
        if recipe.owner_id != actor_id:
            raise HTTPException(status_code=403, detail="Not allowed to modify this recipe")
        data = recipe.model_copy(deep=True)
        if patch.title is not None:
            data.title = patch.title
        if patch.description is not None:
            data.description = patch.description
        if patch.ingredients is not None:
            data.ingredients = patch.ingredients
        if patch.instructions is not None:
            data.instructions = patch.instructions
        if patch.tags is not None:
            data.tags = [t.lower() for t in patch.tags]
        data.updated_at = _now()
        _RECIPES[recipe_id] = data
        return data

    @staticmethod
    def delete(recipe_id: str, actor_id: str) -> None:
        recipe = RecipeService.get(recipe_id)
        if recipe.owner_id != actor_id:
            raise HTTPException(status_code=403, detail="Not allowed to delete this recipe")
        _RECIPES.pop(recipe_id, None)
        # Remove from any favorites
        for uid, favs in _FAVORITES.items():
            if recipe_id in favs:
                favs.remove(recipe_id)

    @staticmethod
    def list_all(skip: int = 0, limit: int = 20, owner_id: Optional[str] = None) -> RecipeListResponse:
        items = list(_RECIPES.values())
        if owner_id:
            items = [r for r in items if r.owner_id == owner_id]
        total = len(items)
        items = items[skip : skip + limit]
        return RecipeListResponse(total=total, items=items)

    @staticmethod
    def search(
        q: Optional[str] = None,
        tags: Optional[List[str]] = None,
        skip: int = 0,
        limit: int = 20,
    ) -> RecipeListResponse:
        items = list(_RECIPES.values())
        if q:
            qs = q.lower()
            items = [
                r
                for r in items
                if qs in r.title.lower()
                or (r.description or "").lower().find(qs) >= 0
                or any(qs in step.lower() for step in r.instructions)
                or any(qs in ing.name.lower() for ing in r.ingredients)
            ]
        if tags:
            tags_lower = {t.lower() for t in tags}
            items = [r for r in items if tags_lower.intersection(set(r.tags))]
        total = len(items)
        items = items[skip : skip + limit]
        return RecipeListResponse(total=total, items=items)

class FavoriteService:
    """Manages user favorites."""

    @staticmethod
    def add(user_id: str, recipe_id: str) -> FavoriteResponse:
        RecipeService.get(recipe_id)  # ensure exists
        favs = _FAVORITES.setdefault(user_id, [])
        if recipe_id not in favs:
            favs.append(recipe_id)
        return FavoriteResponse(user_id=user_id, recipe_ids=favs)

    @staticmethod
    def remove(user_id: str, recipe_id: str) -> FavoriteResponse:
        favs = _FAVORITES.setdefault(user_id, [])
        if recipe_id in favs:
            favs.remove(recipe_id)
        return FavoriteResponse(user_id=user_id, recipe_ids=favs)

    @staticmethod
    def list(user_id: str) -> FavoriteResponse:
        favs = _FAVORITES.setdefault(user_id, [])
        return FavoriteResponse(user_id=user_id, recipe_ids=favs)

# ------------------------------------------------------------------------------
# FastAPI app
# ------------------------------------------------------------------------------

openapi_tags = [
    {"name": "Health", "description": "Health and diagnostics endpoints."},
    {"name": "Auth", "description": "User authentication and management."},
    {"name": "Recipes", "description": "Create, read, update, delete recipes."},
    {"name": "Favorites", "description": "Manage favorite recipes for users."},
]

app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    openapi_tags=openapi_tags,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------------------

@app.get("/", tags=["Health"], summary="Health Check", operation_id="health_check")
def health_check() -> Dict[str, str]:
    """
    Health check endpoint to verify the API is running.

    Returns:
        JSON with a message confirming API health.
    """
    # Include minimal DB info to help diagnostics; do not reveal secrets
    db_status = "configured" if settings.db_url else "not_configured"
    return {"message": "Healthy", "db": db_status, "version": settings.app_version}

# PUBLIC_INTERFACE
@app.post("/auth/register", response_model=TokenResponse, tags=["Auth"], summary="Register a new user", operation_id="auth_register")
def register_user(payload: UserCreate = Body(...)) -> TokenResponse:
    """
    Register a new user account and return an access token.

    Body:
        email: User email
        password: Password (plaintext in demo)
        full_name: Optional

    Returns:
        TokenResponse with bearer access token.
    """
    user = UserService.create_user(payload)
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, token_type="bearer")

# PUBLIC_INTERFACE
@app.post("/auth/login", response_model=TokenResponse, tags=["Auth"], summary="Login and get token", operation_id="auth_login")
def login(payload: LoginRequest = Body(...)) -> TokenResponse:
    """
    Authenticate a user and return an access token.

    Body:
        email: User email
        password: Password

    Returns:
        TokenResponse with bearer token if credentials are valid.
    """
    user = UserService.authenticate(payload.email, payload.password)
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, token_type="bearer")

# PUBLIC_INTERFACE
@app.get("/auth/me", response_model=User, tags=["Auth"], summary="Get current user", operation_id="auth_me")
def me(current_user: User = Depends(get_current_user)) -> User:
    """
    Get current authenticated user.

    Headers:
        Authorization: Bearer <token>

    Returns:
        The current user profile.
    """
    return current_user

# PUBLIC_INTERFACE
@app.post("/recipes", response_model=Recipe, tags=["Recipes"], summary="Create recipe", operation_id="recipes_create", status_code=201)
def create_recipe(payload: RecipeCreate, current_user: User = Depends(get_current_user)) -> Recipe:
    """
    Create a new recipe owned by the current user.

    Body:
        title, description, ingredients, instructions, tags

    Returns:
        The created recipe.
    """
    return RecipeService.create(owner_id=current_user.id, data=payload)

# PUBLIC_INTERFACE
@app.get("/recipes", response_model=RecipeListResponse, tags=["Recipes"], summary="List recipes", operation_id="recipes_list")
def list_recipes(
    skip: int = Query(0, ge=0, description="Number of items to skip for pagination"),
    limit: int = Query(20, ge=1, le=100, description="Max number of items to return"),
    owner_id: Optional[str] = Query(None, description="Filter recipes by owner id"),
) -> RecipeListResponse:
    """
    List recipes with optional owner filter and pagination.

    Query Params:
        skip: Offset
        limit: Size
        owner_id: User id to filter by

    Returns:
        Paginated list of recipes.
    """
    return RecipeService.list_all(skip=skip, limit=limit, owner_id=owner_id)

# PUBLIC_INTERFACE
@app.get("/recipes/search", response_model=RecipeListResponse, tags=["Recipes"], summary="Search recipes", operation_id="recipes_search")
def search_recipes(
    q: Optional[str] = Query(None, description="Full text query across title, description, ingredients, instructions"),
    tags: Optional[List[str]] = Query(None, description="Filter by any of the provided tags"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> RecipeListResponse:
    """
    Search recipes by text and/or tags with pagination.

    Query Params:
        q: Text query
        tags: Tag filters
        skip: Offset
        limit: Size

    Returns:
        Paginated search results.
    """
    return RecipeService.search(q=q, tags=tags, skip=skip, limit=limit)

# PUBLIC_INTERFACE
@app.get("/recipes/{recipe_id}", response_model=Recipe, tags=["Recipes"], summary="Get recipe", operation_id="recipes_get")
def get_recipe(recipe_id: str = Path(..., description="Recipe ID")) -> Recipe:
    """
    Retrieve a recipe by id.

    Path:
        recipe_id: The recipe identifier

    Returns:
        The recipe.
    """
    return RecipeService.get(recipe_id)

# PUBLIC_INTERFACE
@app.patch("/recipes/{recipe_id}", response_model=Recipe, tags=["Recipes"], summary="Update recipe", operation_id="recipes_update")
def update_recipe(
    recipe_id: str = Path(..., description="Recipe ID"),
    payload: RecipeUpdate = Body(...),
    current_user: User = Depends(get_current_user),
) -> Recipe:
    """
    Update a recipe. Only the owner can update.

    Headers:
        Authorization: Bearer <token>

    Path:
        recipe_id

    Body:
        Any fields to update

    Returns:
        Updated recipe.
    """
    return RecipeService.update(recipe_id, actor_id=current_user.id, patch=payload)

# PUBLIC_INTERFACE
@app.delete("/recipes/{recipe_id}", status_code=204, tags=["Recipes"], summary="Delete recipe", operation_id="recipes_delete")
def delete_recipe(
    recipe_id: str = Path(..., description="Recipe ID"),
    current_user: User = Depends(get_current_user),
) -> None:
    """
    Delete a recipe. Only the owner can delete.

    Headers:
        Authorization: Bearer <token>

    Path:
        recipe_id

    Returns:
        No content.
    """
    RecipeService.delete(recipe_id, actor_id=current_user.id)
    return None

# PUBLIC_INTERFACE
@app.get("/favorites", response_model=FavoriteResponse, tags=["Favorites"], summary="List favorites", operation_id="favorites_list")
def list_favorites(current_user: User = Depends(get_current_user)) -> FavoriteResponse:
    """
    List favorite recipe ids for the current user.

    Headers:
        Authorization: Bearer <token>
    """
    return FavoriteService.list(user_id=current_user.id)

# PUBLIC_INTERFACE
@app.post("/favorites/{recipe_id}", response_model=FavoriteResponse, tags=["Favorites"], summary="Add favorite", operation_id="favorites_add")
def add_favorite(
    recipe_id: str = Path(..., description="Recipe ID"),
    current_user: User = Depends(get_current_user),
) -> FavoriteResponse:
    """
    Add a recipe to favorites.

    Headers:
        Authorization: Bearer <token>
    """
    return FavoriteService.add(user_id=current_user.id, recipe_id=recipe_id)

# PUBLIC_INTERFACE
@app.delete("/favorites/{recipe_id}", response_model=FavoriteResponse, tags=["Favorites"], summary="Remove favorite", operation_id="favorites_remove")
def remove_favorite(
    recipe_id: str = Path(..., description="Recipe ID"),
    current_user: User = Depends(get_current_user),
) -> FavoriteResponse:
    """
    Remove a recipe from favorites.

    Headers:
        Authorization: Bearer <token>
    """
    return FavoriteService.remove(user_id=current_user.id, recipe_id=recipe_id)


# ------------------------------------------------------------------------------
# Notes for future DB integration
# ------------------------------------------------------------------------------
"""
To integrate a real database:
- Replace in-memory stores with repository implementations.
- Use settings.db_url as the connection string (provided via .env).
- Consider SQLAlchemy or Prisma for Python. Create models and migrations.
- Update services to perform CRUD via the repositories.
- Replace plaintext password with hashed passwords (e.g., passlib/bcrypt).
- Replace opaque token store with JWT (e.g., PyJWT) and a secret key from env.
"""

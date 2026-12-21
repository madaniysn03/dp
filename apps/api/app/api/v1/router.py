from fastapi import APIRouter

from app.api.v1 import stores

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(stores.router)

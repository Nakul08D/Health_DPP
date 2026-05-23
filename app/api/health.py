from fastapi import APIRouter
from pydantic import BaseModel
from typing import Dict

router = APIRouter()

class HealthResponse(BaseModel):
    status: str
    version: str

@router.get("/health", response_model=HealthResponse)
async def health_check() -> Dict:
    """
    Health check endpoint to verify the API is running
    """
    from main import app
    return {
        "status": "healthy",
        "version": app.version
    } 
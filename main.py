"""
Main FastAPI application for Get Recommendations API.

This module provides the REST API endpoint to retrieve job recommendations
for candidates by executing the USP_SC_Get_JobSeekerRecommenededJobList stored procedure.
"""

from fastapi import FastAPI, HTTPException, Query, status, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
import logging
import uvicorn
import asyncio
from contextlib import asynccontextmanager
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from database_service import (
    get_recommendations,
    DatabaseConnectionError,
    DatabaseQueryError,
    DatabaseTimeoutError
)
from db_pool import close_db_pool, get_db_pool
from cache_manager import get_cache_manager
from config import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for FastAPI application.
    
    Handles startup and shutdown events:
    - Startup: Initializes database connection pool
    - Shutdown: Closes database connections and cleans up resources
    
    Args:
        app (FastAPI): The FastAPI application instance
    """
    # Startup
    logger.info("Starting up application...")
    try:
        # Initialize database pool
        get_db_pool()
        logger.info("Database pool initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database pool: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down application...")
    try:
        close_db_pool()
        logger.info("Database pool closed successfully")
    except Exception as e:
        logger.error(f"Error during shutdown: {e}")


# Create FastAPI application
app = FastAPI(
    title="Get Recommendations API",
    description="API to retrieve job recommendations for candidates",
    version="1.0.0",
    lifespan=lifespan
)

# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """
    Root endpoint providing API information.
    
    Returns:
        Dict[str, str]: API information and status
    """
    return {
        "message": "Get Recommendations API",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "health": "/health",
            "recommendations": "/api/recommendations?candidate_id={candidate_id}"
        }
    }


@app.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    Checks the health of the API and database connection pool.
    
    Returns:
        Dict[str, Any]: Health status information
    """
    try:
        # Check database pool
        db_pool = get_db_pool()
        cache = get_cache_manager()
        
        # Try to get a connection (without actually using it)
        async with db_pool.get_connection() as conn:
            # Connection successful
            pass
        
        return {
            "status": "healthy",
            "database": "connected",
            "cache": cache.get_stats()
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service unhealthy: {str(e)}"
        )


@app.get("/api/recommendations")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute" if settings.rate_limit_enabled else "1000/minute")
async def get_job_recommendations(
    request: Request,
    candidate_id: int = Query(..., description="The candidate ID to get recommendations for", gt=0),
    use_cache: Optional[bool] = Query(True, description="Whether to use cache for this request")
) -> JSONResponse:
    """
    Get job recommendations for a candidate.
    
    This endpoint executes the USP_SC_Get_JobSeekerRecommenededJobList stored procedure
    with the provided candidate_id and returns job recommendations in JSON format.
    
    The stored procedure is called with the following constant parameters:
    - PageNo: 1
    - PageSize: 10
    - JobActivityTypeID: 0
    
    Args:
        candidate_id (int): The candidate ID (required, must be > 0)
        use_cache (bool, optional): Whether to use cache. Defaults to True.
        
    Returns:
        JSONResponse: JSON response containing:
            - candidate_id: The candidate ID
            - recommendations: List of job recommendations with clean key names
            - total_count: Total number of recommendations available
            - page_no: Current page number (always 1)
            - page_size: Page size (always 10)
            
    Raises:
        HTTPException: 
            - 400: If candidate_id is invalid
            - 500: If database operation fails
            - 503: If service is unavailable
            
    Example:
        GET /api/recommendations?candidate_id=1236
        
        Response:
        {
            "candidate_id": 1236,
            "recommendations": [
                {
                    "Jobtitle": "Software Developer",
                    "JobDescription": "...",
                    "Duration": "Permanent",
                    "Category": "IT",
                    "JobType": "Full-time",
                    "Remote/On-site": "Remote",
                    "Client": "Tech Corp",
                    "Location": "New York, NY",
                    ...
                }
            ],
            "total_count": 50,
            "page_no": 1,
            "page_size": 10
        }
    """
    try:
        logger.info(f"Received request for candidate_id={candidate_id}, use_cache={use_cache}")
        
        # Execute with timeout
        try:
            result = await asyncio.wait_for(
                get_recommendations(
                    candidate_id=candidate_id,
                    use_cache=use_cache
                ),
                timeout=settings.request_timeout
            )
        except asyncio.TimeoutError:
            logger.error(f"Request timeout for candidate_id={candidate_id} after {settings.request_timeout}s")
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail=f"Request timed out after {settings.request_timeout} seconds"
            )
        
        logger.info(
            f"Successfully retrieved {len(result.get('recommendations', []))} "
            f"recommendations for candidate_id={candidate_id}"
        )
        
        return JSONResponse(
            content=result,
            status_code=status.HTTP_200_OK
        )
        
    except ValueError as e:
        logger.warning(f"Invalid request parameter: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except DatabaseConnectionError as e:
        logger.error(f"Database connection error for candidate_id={candidate_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database service temporarily unavailable. Please try again later."
        )
    except DatabaseQueryError as e:
        logger.error(f"Database query error for candidate_id={candidate_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred while processing your request."
        )
    except DatabaseTimeoutError as e:
        logger.error(f"Database timeout for candidate_id={candidate_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Database operation timed out. Please try again later."
        )
    except HTTPException:
        # Re-raise HTTP exceptions (like timeout)
        raise
    except Exception as e:
        logger.error(
            f"Unexpected error retrieving recommendations for candidate_id={candidate_id}: {e}",
            exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred. Please try again later."
        )


@app.get("/api/cache/stats")
async def get_cache_stats():
    """
    Get cache statistics.
    
    Returns:
        Dict[str, Any]: Cache statistics including entry counts and TTL
    """
    cache = get_cache_manager()
    return cache.get_stats()


@app.delete("/api/cache/clear")
async def clear_cache():
    """
    Clear all cached entries.
    
    Returns:
        Dict[str, str]: Confirmation message
    """
    cache = get_cache_manager()
    cache.clear()
    return {"message": "Cache cleared successfully"}


if __name__ == "__main__":
    """
    Run the FastAPI application using uvicorn.
    
    The application will start on the host and port specified in settings.
    """
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
        log_level="info"
    )


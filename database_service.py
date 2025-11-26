"""
Database service module for executing stored procedures.

This module provides async functions to execute SQL Server stored procedures
and handle result set processing.
"""

import pyodbc
import asyncio
from typing import List, Dict, Any, Optional
import logging
from datetime import datetime, date
from decimal import Decimal
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    RetryError
)
from db_pool import get_db_pool
from config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _serialize_value(value: Any) -> Any:
    """
    Serialize a value to a JSON-compatible format.
    
    Converts datetime, date, and Decimal objects to strings/numbers.
    
    Args:
        value (Any): The value to serialize
        
    Returns:
        Any: JSON-serializable value
        
    Example:
        >>> _serialize_value(datetime(2024, 1, 15, 10, 30, 0))
        '2024-01-15T10:30:00'
    """
    if isinstance(value, datetime):
        return value.isoformat()
    elif isinstance(value, date):
        return value.isoformat()
    elif isinstance(value, Decimal):
        return float(value)
    elif value is None:
        return None
    else:
        return value


def _convert_row_to_dict(cursor: pyodbc.Cursor, row: pyodbc.Row) -> Dict[str, Any]:
    """
    Convert a pyodbc row to a dictionary with JSON-serializable values.
    
    Args:
        cursor (pyodbc.Cursor): The database cursor
        row (pyodbc.Row): The row to convert
        
    Returns:
        Dict[str, Any]: Dictionary representation of the row with serialized values
    """
    columns = [column[0] for column in cursor.description]
    row_dict = dict(zip(columns, row))
    
    # Serialize all values to ensure JSON compatibility
    return {key: _serialize_value(value) for key, value in row_dict.items()}


def _map_result_keys(result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Map stored procedure result keys to clean API response keys.
    Only returns the fields specified in the key mapping.
    
    Args:
        result (Dict[str, Any]): Original result dictionary from stored procedure
        
    Returns:
        Dict[str, Any]: Result dictionary with mapped keys, containing only specified fields
        
    Example:
        >>> original = {"JobTitleText": "Developer", "RequirementJobDescription": "...", "RequirementID": 123}
        >>> mapped = _map_result_keys(original)
        >>> mapped
        {"Jobtitle": "Developer", "JobDescription": "..."}
    """
    key_mapping = {
        "JobTitleText": "Jobtitle",
        "RequirementJobDescription": "JobDescription",
        "RequirementDuration": "Duration",
        "CategoryName": "Category",
        "JobTypeText": "JobType",
        "RemoteOptionType": "Remote/On-site",
        "ClientName": "Client",
        "Location": "Location"
    }
    
    mapped_result = {}
    # Only include fields that are in the key_mapping
    for key, value in result.items():
        if key in key_mapping:
            mapped_key = key_mapping[key]
            mapped_result[mapped_key] = value
    
    return mapped_result


# Define custom exceptions for better error handling
class DatabaseConnectionError(Exception):
    """Raised when database connection fails."""
    pass


class DatabaseQueryError(Exception):
    """Raised when database query execution fails."""
    pass


class DatabaseTimeoutError(Exception):
    """Raised when database operation times out."""
    pass


def _is_retryable_error(exception: Exception) -> bool:
    """
    Determine if an exception is retryable.
    
    Transient errors that can be retried:
    - Connection timeouts
    - Connection lost
    - Deadlock
    - Temporary network issues
    
    Args:
        exception (Exception): The exception to check
        
    Returns:
        bool: True if the error is retryable, False otherwise
    """
    if isinstance(exception, pyodbc.Error):
        error_code = getattr(exception, 'args', [None])[0] if exception.args else None
        
        # SQL Server error codes that are retryable
        retryable_codes = [
            '08S01',  # Communication link failure
            '40001',  # Serialization failure
            '40003',  # Statement completion unknown
            '40P01',  # Deadlock detected
            'HY000',  # General error (check message)
        ]
        
        # Check error code
        if error_code in retryable_codes:
            return True
        
        # Check error message for transient issues
        error_msg = str(exception).lower()
        transient_keywords = [
            'timeout',
            'connection',
            'network',
            'deadlock',
            'temporary',
            'retry',
            'lost connection'
        ]
        
        if any(keyword in error_msg for keyword in transient_keywords):
            return True
    
    return False


async def execute_stored_procedure(
    candidate_id: int,
    page_no: int = 1,
    page_size: int = 10,
    job_activity_type_id: int = 0
) -> List[Dict[str, Any]]:
    """
    Execute the USP_SC_Get_JobSeekerRecommenededJobList stored procedure.
    
    This function executes the stored procedure asynchronously with retry logic
    for transient failures and returns the results with clean key names mapped
    according to the API specification.
    
    Args:
        candidate_id (int): The candidate ID to get recommendations for
        page_no (int): Page number for pagination (default: 1)
        page_size (int): Number of records per page (default: 10)
        job_activity_type_id (int): Job activity type ID (default: 0)
        
    Returns:
        List[Dict[str, Any]]: List of job recommendation dictionaries with mapped keys
        
    Raises:
        ValueError: If candidate_id is invalid
        DatabaseConnectionError: If database connection fails after retries
        DatabaseQueryError: If query execution fails (non-retryable)
        DatabaseTimeoutError: If operation times out
        
    Example:
        >>> results = await execute_stored_procedure(candidate_id=1236)
        >>> print(results[0])
        {
            "Jobtitle": "Software Developer",
            "JobDescription": "...",
            "Duration": "Permanent",
            ...
        }
    """
    if not candidate_id or candidate_id <= 0:
        raise ValueError("candidate_id must be a positive integer")
    
    logger.info(
        f"Executing stored procedure for candidate_id={candidate_id}, "
        f"page_no={page_no}, page_size={page_size}, job_activity_type_id={job_activity_type_id}"
    )
    
    db_pool = get_db_pool()
    loop = asyncio.get_event_loop()
    
    # Retry decorator for transient database errors
    @retry(
        stop=stop_after_attempt(settings.db_retry_attempts),
        wait=wait_exponential(multiplier=1, min=settings.db_retry_delay, max=10),
        retry=retry_if_exception_type((pyodbc.Error, DatabaseConnectionError)),
        reraise=True
    )
    async def _execute_with_retry():
        """Execute stored procedure with retry logic."""
        async with db_pool.get_connection() as conn:
            # Execute stored procedure in thread pool executor
            def _execute():
                """
                Internal function to execute stored procedure synchronously.
                
                This runs in a thread pool executor to avoid blocking the event loop.
                """
                try:
                    cursor = conn.cursor()
                    
                    # Execute stored procedure with parameters
                    # Using positional parameters for pyodbc
                    cursor.execute(
                        """
                        EXEC [dbo].[USP_SC_Get_JobSeekerRecommenededJobList]
                            @PageNo = ?,
                            @PageSize = ?,
                            @CandidateID = ?,
                            @JobActivityTypeID = ?
                        """,
                        (page_no, page_size, candidate_id, job_activity_type_id)
                    )
                    
                    # Handle multiple result sets and PRINT statements
                    # The stored procedure may have PRINT statements or multiple result sets
                    results = []
                    
                    # Process all result sets
                    while True:
                        # Check if there are rows in the current result set
                        if cursor.description:
                            # This is a result set with data
                            rows = cursor.fetchall()
                            
                            # Convert rows to dictionaries
                            for row in rows:
                                results.append(_convert_row_to_dict(cursor, row))
                        
                        # Try to move to the next result set
                        if not cursor.nextset():
                            # No more result sets
                            break
                    
                    cursor.close()
                    
                    logger.info(f"Stored procedure executed successfully. Returned {len(results)} records")
                    return results
                    
                except pyodbc.OperationalError as e:
                    # Connection/network errors - retryable
                    logger.warning(f"Operational error executing stored procedure: {e}")
                    if _is_retryable_error(e):
                        raise DatabaseConnectionError(f"Transient database error: {e}") from e
                    raise DatabaseQueryError(f"Database operational error: {e}") from e
                    
                except pyodbc.ProgrammingError as e:
                    # SQL/programming errors - usually not retryable
                    logger.error(f"Programming error executing stored procedure: {e}")
                    raise DatabaseQueryError(f"Database programming error: {e}") from e
                    
                except pyodbc.DatabaseError as e:
                    # General database errors
                    logger.error(f"Database error executing stored procedure: {e}")
                    if _is_retryable_error(e):
                        raise DatabaseConnectionError(f"Transient database error: {e}") from e
                    raise DatabaseQueryError(f"Database error: {e}") from e
                    
                except pyodbc.Error as e:
                    # Other pyodbc errors
                    logger.error(f"PyODBC error executing stored procedure: {e}")
                    if _is_retryable_error(e):
                        raise DatabaseConnectionError(f"Transient database error: {e}") from e
                    raise DatabaseQueryError(f"Database error: {e}") from e
                    
                except Exception as e:
                    # Unexpected errors
                    logger.error(f"Unexpected error executing stored procedure: {e}", exc_info=True)
                    raise DatabaseQueryError(f"Unexpected error: {e}") from e
            
            # Run the blocking database operation in executor
            results = await loop.run_in_executor(None, _execute)
            return results
    
    try:
        # Execute with retry logic
        results = await _execute_with_retry()
        
        # Map result keys to clean API response format
        mapped_results = [_map_result_keys(result) for result in results]
        
        return mapped_results
        
    except RetryError as e:
        # All retries exhausted
        logger.error(f"All retry attempts exhausted for candidate_id={candidate_id}: {e}")
        raise DatabaseConnectionError(
            f"Failed to execute stored procedure after {settings.db_retry_attempts} attempts: {e}"
        ) from e
    except (DatabaseConnectionError, DatabaseQueryError) as e:
        # Re-raise specific database errors
        raise
    except Exception as e:
        # Catch any other unexpected errors
        logger.error(f"Unexpected error in execute_stored_procedure: {e}", exc_info=True)
        raise DatabaseQueryError(f"Unexpected error: {e}") from e


async def get_recommendations(
    candidate_id: int,
    use_cache: bool = True
) -> Dict[str, Any]:
    """
    Get job recommendations for a candidate with optional caching.
    
    This is the main function to retrieve job recommendations. It handles
    caching, executes the stored procedure, and returns formatted results.
    
    Args:
        candidate_id (int): The candidate ID to get recommendations for
        use_cache (bool): Whether to use cache for this request (default: True)
        
    Returns:
        Dict[str, Any]: Dictionary containing recommendations and metadata
        
    Raises:
        ValueError: If candidate_id is invalid
        DatabaseConnectionError: If database connection fails after retries
        DatabaseQueryError: If database query execution fails
        DatabaseTimeoutError: If operation times out
        
    Example:
        >>> response = await get_recommendations(candidate_id=1236)
        >>> print(response)
        {
            "candidate_id": 1236,
            "recommendations": [...],
            "total_count": 50,
            "page_no": 1,
            "page_size": 10
        }
    """
    # Constants as specified
    PAGE_NO = 1
    PAGE_SIZE = 10
    JOB_ACTIVITY_TYPE_ID = 0
    
    # Check cache if enabled
    if use_cache:
        from cache_manager import get_cache_manager
        cache = get_cache_manager()
        cached_result = cache.get(candidate_id, PAGE_NO, PAGE_SIZE, JOB_ACTIVITY_TYPE_ID)
        
        if cached_result is not None:
            logger.info(f"Returning cached results for candidate_id={candidate_id}")
            return cached_result
    
    # Execute stored procedure
    recommendations = await execute_stored_procedure(
        candidate_id=candidate_id,
        page_no=PAGE_NO,
        page_size=PAGE_SIZE,
        job_activity_type_id=JOB_ACTIVITY_TYPE_ID
    )
    
    # Extract total count from first record if available
    # TotalCount is added to every row by the stored procedure using COUNT(0) OVER ()
    total_count = None
    if recommendations:
        # TotalCount is in every row, extract from first and remove from all
        first_record = recommendations[0]
        if "TotalCount" in first_record:
            total_count = first_record.get("TotalCount")
            # Remove TotalCount from all records
            for record in recommendations:
                record.pop("TotalCount", None)
        elif "totalCount" in first_record:
            total_count = first_record.get("totalCount")
            # Remove totalCount from all records
            for record in recommendations:
                record.pop("totalCount", None)
    
    # Build response
    response = {
        "candidate_id": candidate_id,
        "recommendations": recommendations,
        "total_count": total_count,
        "page_no": PAGE_NO,
        "page_size": PAGE_SIZE
    }
    
    # Cache the result if caching is enabled
    if use_cache:
        from cache_manager import get_cache_manager
        cache = get_cache_manager()
        cache.set(candidate_id, PAGE_NO, PAGE_SIZE, JOB_ACTIVITY_TYPE_ID, response)
    
    return response


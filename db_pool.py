"""
Database connection pool manager module.

This module provides async database connection pooling using pyodbc
with thread-safe connection management.
"""

import pyodbc
import asyncio
from typing import Optional
from contextlib import asynccontextmanager
from queue import Queue, Empty
import threading
import logging
from config import settings, get_connection_string

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DatabasePool:
    """
    Thread-safe database connection pool for SQL Server.
    
    Manages a pool of pyodbc connections that can be reused across
    async operations. Connections are created on-demand and cached
    for reuse.
    
    Attributes:
        connection_string (str): SQL Server connection string
        pool_size (int): Maximum number of connections in the pool
        max_overflow (int): Maximum additional connections beyond pool_size
        pool_timeout (int): Timeout in seconds for acquiring a connection
        _pool (Queue): Thread-safe queue holding available connections
        _created_connections (int): Current number of created connections
        _lock (threading.Lock): Lock for thread-safe operations
    """
    
    def __init__(
        self,
        connection_string: str,
        pool_size: int = 10,
        max_overflow: int = 20,
        pool_timeout: int = 30
    ):
        """
        Initialize the database connection pool.
        
        Args:
            connection_string (str): SQL Server connection string
            pool_size (int): Maximum number of connections in the pool
            max_overflow (int): Maximum additional connections beyond pool_size
            pool_timeout (int): Timeout in seconds for acquiring a connection
        """
        self.connection_string = connection_string
        self.pool_size = pool_size
        self.max_overflow = max_overflow
        self.pool_timeout = pool_timeout
        self._pool: Queue = Queue(maxsize=pool_size + max_overflow)
        self._created_connections = 0
        self._lock = threading.Lock()
        logger.info(f"Database pool initialized with size {pool_size}, max overflow {max_overflow}")
    
    def _create_connection(self) -> pyodbc.Connection:
        """
        Create a new database connection.
        
        Returns:
            pyodbc.Connection: A new database connection
            
        Raises:
            pyodbc.Error: If connection creation fails
        """
        try:
            conn = pyodbc.connect(self.connection_string, timeout=10)
            logger.debug("New database connection created")
            return conn
        except pyodbc.Error as e:
            logger.error(f"Failed to create database connection: {e}")
            raise
    
    def _is_connection_alive(self, conn: pyodbc.Connection) -> bool:
        """
        Check if a database connection is still alive and usable.
        
        Performs a more robust health check by executing a simple query
        and checking connection state.
        
        Args:
            conn (pyodbc.Connection): The connection to check
            
        Returns:
            bool: True if connection is alive, False otherwise
        """
        try:
            # Check if connection is closed
            if conn.closed:
                return False
            
            # Execute a simple query with timeout
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            
            # Check connection state
            # pyodbc doesn't have a direct state property, but if we got here, it's alive
            return True
        except (pyodbc.Error, AttributeError, Exception) as e:
            logger.debug(f"Connection health check failed: {e}")
            return False
    
    def _get_connection(self) -> Optional[pyodbc.Connection]:
        """
        Get a connection from the pool or create a new one.
        
        Returns:
            Optional[pyodbc.Connection]: A database connection or None if pool is exhausted
        """
        try:
            # Try to get an existing connection from the pool
            conn = self._pool.get_nowait()
            
            # Perform robust health check
            if self._is_connection_alive(conn):
                logger.debug("Reusing existing connection from pool")
                return conn
            else:
                # Connection is dead, close it and create a new one
                try:
                    conn.close()
                except Exception:
                    pass
                logger.warning("Dead connection removed from pool, creating new one")
                with self._lock:
                    self._created_connections -= 1
        except Empty:
            # No connection available in pool
            pass
        
        # Create a new connection if we haven't exceeded limits
        with self._lock:
            if self._created_connections < self.pool_size + self.max_overflow:
                conn = self._create_connection()
                self._created_connections += 1
                logger.debug(f"Created new connection. Total: {self._created_connections}")
                return conn
        
        return None
    
    def _return_connection(self, conn: pyodbc.Connection) -> None:
        """
        Return a connection to the pool.
        
        Args:
            conn (pyodbc.Connection): The connection to return to the pool
        """
        try:
            self._pool.put_nowait(conn)
            logger.debug("Connection returned to pool")
        except:
            # Pool is full, close the connection
            try:
                conn.close()
                with self._lock:
                    self._created_connections -= 1
                logger.debug("Pool full, connection closed")
            except:
                pass
    
    @asynccontextmanager
    async def get_connection(self):
        """
        Async context manager for getting a database connection from the pool.
        
        Yields:
            pyodbc.Connection: A database connection from the pool
            
        Raises:
            TimeoutError: If no connection is available within the timeout period
            RuntimeError: If connection acquisition fails
            
        Example:
            >>> async with db_pool.get_connection() as conn:
            ...     cursor = conn.cursor()
            ...     cursor.execute("SELECT * FROM table")
        """
        # Run blocking operations in thread pool
        loop = asyncio.get_event_loop()
        
        # Try to get connection with timeout
        start_time = asyncio.get_event_loop().time()
        conn = None
        
        while conn is None:
            conn = await loop.run_in_executor(None, self._get_connection)
            
            if conn is None:
                elapsed = asyncio.get_event_loop().time() - start_time
                if elapsed >= self.pool_timeout:
                    raise TimeoutError(
                        f"Failed to acquire connection from pool within {self.pool_timeout} seconds"
                    )
                await asyncio.sleep(0.1)  # Wait 100ms before retrying
        
        try:
            yield conn
        finally:
            # Return connection to pool in executor
            await loop.run_in_executor(None, self._return_connection, conn)
    
    def close_all(self) -> None:
        """
        Close all connections in the pool.
        
        This method should be called during application shutdown to properly
        clean up all database connections.
        """
        logger.info("Closing all connections in pool")
        while not self._pool.empty():
            try:
                conn = self._pool.get_nowait()
                conn.close()
            except:
                pass
        
        with self._lock:
            self._created_connections = 0
        logger.info("All connections closed")


# Global database pool instance
_db_pool: Optional[DatabasePool] = None


def get_db_pool() -> DatabasePool:
    """
    Get or create the global database pool instance.
    
    Returns:
        DatabasePool: The global database connection pool
        
    Raises:
        RuntimeError: If database pool initialization fails
    """
    global _db_pool
    
    if _db_pool is None:
        try:
            connection_string = get_connection_string()
            _db_pool = DatabasePool(
                connection_string=connection_string,
                pool_size=settings.db_pool_size,
                max_overflow=settings.db_max_overflow,
                pool_timeout=settings.db_pool_timeout
            )
            logger.info("Global database pool created")
        except Exception as e:
            logger.error(f"Failed to create database pool: {e}")
            raise RuntimeError(f"Database pool initialization failed: {e}")
    
    return _db_pool


def close_db_pool() -> None:
    """
    Close the global database pool and all its connections.
    
    This should be called during application shutdown.
    """
    global _db_pool
    
    if _db_pool is not None:
        _db_pool.close_all()
        _db_pool = None
        logger.info("Global database pool closed")


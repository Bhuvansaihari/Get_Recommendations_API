"""
Caching module for API responses.

This module provides caching with TTL (Time To Live) support for caching
stored procedure results. Supports both in-memory and Redis caching.
"""

import time
import hashlib
import json
from typing import Any, Optional, Dict, Tuple
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Try to import Redis, fall back to None if not available
try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("Redis not available. Install redis package for distributed caching.")


class CacheManager:
    """
    In-memory cache manager with TTL support.
    
    Stores cached data with expiration times. Automatically evicts
    expired entries when accessed.
    
    Attributes:
        _cache (Dict[str, Tuple[Any, float]]): Cache storage mapping keys to (value, expiration_time)
        default_ttl (int): Default time-to-live in seconds
    """
    
    def __init__(self, default_ttl: int = 300):
        """
        Initialize the cache manager.
        
        Args:
            default_ttl (int): Default time-to-live in seconds (default: 300 = 5 minutes)
        """
        self._cache: Dict[str, Tuple[Any, float]] = {}
        self.default_ttl = default_ttl
        logger.info(f"Cache manager initialized with TTL: {default_ttl}s")
    
    def _generate_key(self, candidate_id: int, page_no: int, page_size: int, job_activity_type_id: int) -> str:
        """
        Generate a cache key from the stored procedure parameters.
        
        Args:
            candidate_id (int): Candidate ID parameter
            page_no (int): Page number parameter
            page_size (int): Page size parameter
            job_activity_type_id (int): Job activity type ID parameter
            
        Returns:
            str: A unique cache key (MD5 hash)
        """
        key_string = f"candidate_{candidate_id}_page_{page_no}_size_{page_size}_activity_{job_activity_type_id}"
        key_hash = hashlib.md5(key_string.encode()).hexdigest()
        return f"recommendations:{key_hash}"
    
    def get(self, candidate_id: int, page_no: int, page_size: int, job_activity_type_id: int) -> Optional[Any]:
        """
        Retrieve a value from the cache if it exists and hasn't expired.
        
        Args:
            candidate_id (int): Candidate ID parameter
            page_no (int): Page number parameter
            page_size (int): Page size parameter
            job_activity_type_id (int): Job activity type ID parameter
            
        Returns:
            Optional[Any]: Cached value if found and not expired, None otherwise
        """
        key = self._generate_key(candidate_id, page_no, page_size, job_activity_type_id)
        
        if key not in self._cache:
            logger.debug(f"Cache miss for key: {key}")
            return None
        
        value, expiration_time = self._cache[key]
        
        # Check if expired
        if time.time() > expiration_time:
            del self._cache[key]
            logger.debug(f"Cache entry expired and removed: {key}")
            return None
        
        logger.debug(f"Cache hit for key: {key}")
        return value
    
    def set(
        self,
        candidate_id: int,
        page_no: int,
        page_size: int,
        job_activity_type_id: int,
        value: Any,
        ttl: Optional[int] = None
    ) -> None:
        """
        Store a value in the cache with an expiration time.
        
        Args:
            candidate_id (int): Candidate ID parameter
            page_no (int): Page number parameter
            page_size (int): Page size parameter
            job_activity_type_id (int): Job activity type ID parameter
            value (Any): Value to cache
            ttl (Optional[int]): Time-to-live in seconds. If None, uses default_ttl
        """
        key = self._generate_key(candidate_id, page_no, page_size, job_activity_type_id)
        expiration_time = time.time() + (ttl or self.default_ttl)
        self._cache[key] = (value, expiration_time)
        logger.debug(f"Value cached with key: {key}, expires in {ttl or self.default_ttl}s")
    
    def clear(self) -> None:
        """
        Clear all entries from the cache.
        """
        count = len(self._cache)
        self._cache.clear()
        logger.info(f"Cache cleared. Removed {count} entries")
    
    def cleanup_expired(self) -> int:
        """
        Remove all expired entries from the cache.
        
        Returns:
            int: Number of expired entries removed
        """
        current_time = time.time()
        expired_keys = [
            key for key, (_, expiration_time) in self._cache.items()
            if current_time > expiration_time
        ]
        
        for key in expired_keys:
            del self._cache[key]
        
        if expired_keys:
            logger.info(f"Cleaned up {len(expired_keys)} expired cache entries")
        
        return len(expired_keys)
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dict[str, Any]: Dictionary containing cache statistics
        """
        current_time = time.time()
        active_entries = sum(
            1 for _, expiration_time in self._cache.values()
            if current_time <= expiration_time
        )
        expired_entries = len(self._cache) - active_entries
        
        return {
            "total_entries": len(self._cache),
            "active_entries": active_entries,
            "expired_entries": expired_entries,
            "default_ttl": self.default_ttl
        }


class RedisCacheManager:
    """
    Redis-based cache manager with TTL support.
    
    Provides distributed caching using Redis, allowing cache to be shared
    across multiple API instances.
    
    Attributes:
        redis_client (redis.Redis): Redis client connection
        default_ttl (int): Default time-to-live in seconds
    """
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        password: Optional[str] = None,
        db: int = 0,
        socket_timeout: int = 5,
        default_ttl: int = 300
    ):
        """
        Initialize the Redis cache manager.
        
        Args:
            host (str): Redis server host
            port (int): Redis server port
            password (Optional[str]): Redis password if required
            db (int): Redis database number
            socket_timeout (int): Socket timeout in seconds
            default_ttl (int): Default time-to-live in seconds
        """
        if not REDIS_AVAILABLE:
            raise RuntimeError("Redis package not installed. Install redis package to use Redis caching.")
        
        try:
            self.redis_client = redis.Redis(
                host=host,
                port=port,
                password=password,
                db=db,
                socket_timeout=socket_timeout,
                decode_responses=True,
                socket_connect_timeout=socket_timeout
            )
            # Test connection
            self.redis_client.ping()
            self.default_ttl = default_ttl
            logger.info(f"Redis cache manager initialized. Host: {host}:{port}, TTL: {default_ttl}s")
        except redis.ConnectionError as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise RuntimeError(f"Failed to connect to Redis: {e}") from e
    
    def _generate_key(self, candidate_id: int, page_no: int, page_size: int, job_activity_type_id: int) -> str:
        """Generate a cache key from the stored procedure parameters."""
        key_string = f"candidate_{candidate_id}_page_{page_no}_size_{page_size}_activity_{job_activity_type_id}"
        key_hash = hashlib.md5(key_string.encode()).hexdigest()
        return f"recommendations:{key_hash}"
    
    def get(self, candidate_id: int, page_no: int, page_size: int, job_activity_type_id: int) -> Optional[Any]:
        """Retrieve a value from Redis cache."""
        try:
            key = self._generate_key(candidate_id, page_no, page_size, job_activity_type_id)
            cached_value = self.redis_client.get(key)
            
            if cached_value is None:
                logger.debug(f"Cache miss for key: {key}")
                return None
            
            logger.debug(f"Cache hit for key: {key}")
            return json.loads(cached_value)
        except redis.RedisError as e:
            logger.warning(f"Redis error during get operation: {e}")
            return None
        except (json.JSONDecodeError, Exception) as e:
            logger.error(f"Error deserializing cached value: {e}")
            return None
    
    def set(
        self,
        candidate_id: int,
        page_no: int,
        page_size: int,
        job_activity_type_id: int,
        value: Any,
        ttl: Optional[int] = None
    ) -> None:
        """Store a value in Redis cache with TTL."""
        try:
            key = self._generate_key(candidate_id, page_no, page_size, job_activity_type_id)
            serialized_value = json.dumps(value)
            ttl_seconds = ttl or self.default_ttl
            
            self.redis_client.setex(key, ttl_seconds, serialized_value)
            logger.debug(f"Value cached in Redis with key: {key}, expires in {ttl_seconds}s")
        except redis.RedisError as e:
            logger.warning(f"Redis error during set operation: {e}")
        except (TypeError, ValueError) as e:
            logger.error(f"Error serializing value for cache: {e}")
    
    def clear(self) -> None:
        """Clear all cache entries (by pattern)."""
        try:
            # Get all keys matching the pattern
            keys = self.redis_client.keys("recommendations:*")
            if keys:
                self.redis_client.delete(*keys)
                logger.info(f"Cleared {len(keys)} entries from Redis cache")
            else:
                logger.info("No cache entries to clear")
        except redis.RedisError as e:
            logger.error(f"Redis error during clear operation: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics from Redis."""
        try:
            keys = self.redis_client.keys("recommendations:*")
            info = self.redis_client.info("stats")
            
            return {
                "total_entries": len(keys),
                "active_entries": len(keys),  # Redis handles expiration automatically
                "expired_entries": 0,  # Redis doesn't track expired separately
                "default_ttl": self.default_ttl,
                "redis_connected": True,
                "redis_keyspace_hits": info.get("keyspace_hits", 0),
                "redis_keyspace_misses": info.get("keyspace_misses", 0)
            }
        except redis.RedisError as e:
            logger.error(f"Redis error getting stats: {e}")
            return {
                "total_entries": 0,
                "active_entries": 0,
                "expired_entries": 0,
                "default_ttl": self.default_ttl,
                "redis_connected": False,
                "error": str(e)
            }


# Global cache instance
_cache_manager: Optional[Any] = None


def get_cache_manager():
    """
    Get or create the global cache manager instance.
    
    Returns either a MemoryCacheManager or RedisCacheManager based on configuration.
    
    Returns:
        CacheManager or RedisCacheManager: The global cache manager
    """
    global _cache_manager
    
    if _cache_manager is None:
        from config import settings
        
        if settings.cache_type.lower() == "redis" and REDIS_AVAILABLE:
            try:
                _cache_manager = RedisCacheManager(
                    host=settings.redis_host,
                    port=settings.redis_port,
                    password=settings.redis_password,
                    db=settings.redis_db,
                    socket_timeout=settings.redis_socket_timeout,
                    default_ttl=settings.cache_ttl
                )
                logger.info("Using Redis cache manager")
            except Exception as e:
                logger.warning(f"Failed to initialize Redis cache, falling back to memory cache: {e}")
                _cache_manager = CacheManager(default_ttl=settings.cache_ttl)
                logger.info("Using in-memory cache manager (fallback)")
        else:
            _cache_manager = CacheManager(default_ttl=settings.cache_ttl)
            if settings.cache_type.lower() == "redis":
                logger.warning("Redis cache type specified but Redis not available. Using memory cache.")
            else:
                logger.info("Using in-memory cache manager")
    
    return _cache_manager


"""
Configuration module for the Get Recommendations API.

This module handles all configuration settings including database connection
parameters and application settings.
"""

import os
from typing import Optional
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Settings(BaseSettings):
    """
    Application settings class.
    
    Reads configuration from environment variables with fallback defaults.
    """
    
    # Database Configuration
    db_server: str = os.getenv("DB_SERVER", "localhost")
    db_database: str = os.getenv("DB_DATABASE", "YourDatabase")
    db_username: Optional[str] = os.getenv("DB_USERNAME", None)
    db_password: Optional[str] = os.getenv("DB_PASSWORD", None)
    db_driver: str = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    db_trust_server_certificate: str = os.getenv("DB_TRUST_SERVER_CERTIFICATE", "yes")
    db_encrypt: str = os.getenv("DB_ENCRYPT", "yes")
    
    # Connection Pool Configuration
    db_pool_size: int = int(os.getenv("DB_POOL_SIZE", "10"))
    db_max_overflow: int = int(os.getenv("DB_MAX_OVERFLOW", "20"))
    db_pool_timeout: int = int(os.getenv("DB_POOL_TIMEOUT", "30"))
    
    # Cache Configuration
    cache_ttl: int = int(os.getenv("CACHE_TTL", "300"))  # 5 minutes default
    cache_type: str = os.getenv("CACHE_TYPE", "memory")  # "memory" or "redis"
    
    # Redis Configuration (if cache_type is "redis")
    redis_host: str = os.getenv("REDIS_HOST", "localhost")
    redis_port: int = int(os.getenv("REDIS_PORT", "6379"))
    redis_password: Optional[str] = os.getenv("REDIS_PASSWORD", None)
    redis_db: int = int(os.getenv("REDIS_DB", "0"))
    redis_socket_timeout: int = int(os.getenv("REDIS_SOCKET_TIMEOUT", "5"))
    
    # API Configuration
    api_host: str = os.getenv("API_HOST", "0.0.0.0")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    request_timeout: int = int(os.getenv("REQUEST_TIMEOUT", "30"))  # seconds
    
    # Rate Limiting Configuration
    rate_limit_enabled: bool = os.getenv("RATE_LIMIT_ENABLED", "true").lower() == "true"
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
    
    # Retry Configuration
    db_retry_attempts: int = int(os.getenv("DB_RETRY_ATTEMPTS", "3"))
    db_retry_delay: float = float(os.getenv("DB_RETRY_DELAY", "1.0"))  # seconds
    
    class Config:
        """Pydantic configuration."""
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()


def get_connection_string() -> str:
    """
    Constructs the SQL Server connection string.
    
    Returns:
        str: A formatted connection string for pyodbc.
        
    Example:
        >>> conn_str = get_connection_string()
        >>> print(conn_str)
        DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;DATABASE=YourDatabase;...
    """
    if settings.db_username and settings.db_password:
        # SQL Server Authentication
        conn_str = (
            f"DRIVER={{{settings.db_driver}}};"
            f"SERVER={settings.db_server};"
            f"DATABASE={settings.db_database};"
            f"UID={settings.db_username};"
            f"PWD={settings.db_password};"
            f"TrustServerCertificate={settings.db_trust_server_certificate};"
            f"Encrypt={settings.db_encrypt};"
        )
    else:
        # Windows Authentication
        conn_str = (
            f"DRIVER={{{settings.db_driver}}};"
            f"SERVER={settings.db_server};"
            f"DATABASE={settings.db_database};"
            f"Trusted_Connection=yes;"
            f"TrustServerCertificate={settings.db_trust_server_certificate};"
            f"Encrypt={settings.db_encrypt};"
        )
    
    return conn_str


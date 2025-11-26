# Get Recommendations API

A FastAPI-based REST API that retrieves job recommendations for candidates by executing the `USP_SC_Get_JobSeekerRecommenededJobList` stored procedure.

## Features

- **Async Operations**: Fully asynchronous API using FastAPI and async database operations
- **Connection Pooling**: Efficient database connection pooling with pyodbc and robust health checks
- **Caching**: In-memory or Redis distributed caching with TTL (Time To Live) support
- **Retry Logic**: Automatic retry for transient database failures with exponential backoff
- **Rate Limiting**: Configurable rate limiting to protect against abuse
- **Request Timeout**: Configurable request timeout to prevent hanging requests
- **Error Handling**: Specific exception types for better error diagnosis
- **Clean JSON Response**: Automatic key mapping for clean API responses
- **SQL Server 18 Driver**: Uses ODBC Driver 18 for SQL Server
- **Comprehensive Documentation**: Full docstrings for all functions and modules

## Prerequisites

- Python 3.8 or higher
- SQL Server with the `USP_SC_Get_JobSeekerRecommenededJobList` stored procedure
- ODBC Driver 18 for SQL Server installed on the system
- (Optional) Redis server for distributed caching

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd Get_Recommendations_API
```

2. Create a virtual environment:
```bash
python -m venv venv
```

3. Activate the virtual environment:
   - Windows:
   ```bash
   venv\Scripts\activate
   ```
   - Linux/Mac:
   ```bash
   source venv/bin/activate
   ```

4. Install dependencies:
```bash
pip install -r requirements.txt
```

5. Configure environment variables:
   - Copy `.env.example` to `.env`
   - Update the database connection settings in `.env`

## Configuration

Create a `.env` file in the root directory with the following variables:

```env
# Database Configuration
DB_SERVER=localhost
DB_DATABASE=YourDatabase
DB_USERNAME=your_username
DB_PASSWORD=your_password
DB_DRIVER=ODBC Driver 18 for SQL Server
DB_TRUST_SERVER_CERTIFICATE=yes
DB_ENCRYPT=yes

# Connection Pool Configuration
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20
DB_POOL_TIMEOUT=30

# Cache Configuration
CACHE_TTL=300
CACHE_TYPE=memory  # "memory" or "redis"

# Redis Configuration (if CACHE_TYPE=redis)
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=
REDIS_DB=0
REDIS_SOCKET_TIMEOUT=5

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
REQUEST_TIMEOUT=30  # seconds

# Rate Limiting Configuration
RATE_LIMIT_ENABLED=true
RATE_LIMIT_PER_MINUTE=60

# Retry Configuration
DB_RETRY_ATTEMPTS=3
DB_RETRY_DELAY=1.0  # seconds
```

### Database Connection

The API supports two authentication methods:

1. **SQL Server Authentication**: Provide `DB_USERNAME` and `DB_PASSWORD`
2. **Windows Authentication**: Leave `DB_USERNAME` and `DB_PASSWORD` empty

## Running the API

### Development Mode

```bash
python main.py
```

Or using uvicorn directly:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Production Mode

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4 --no-access-log
```

**Important**: Remove `reload=True` from `main.py` when running in production.

The API will be available at `http://localhost:8000`

## API Endpoints

### Get Job Recommendations

**GET** `/api/recommendations`

Retrieves job recommendations for a candidate.

**Query Parameters:**
- `candidate_id` (required, integer): The candidate ID to get recommendations for
- `use_cache` (optional, boolean, default: true): Whether to use cache for this request

**Example Request:**
```bash
curl "http://localhost:8000/api/recommendations?candidate_id=1236"
```

**Example Response:**
```json
{
  "candidate_id": 1236,
  "recommendations": [
    {
      "Jobtitle": "Software Developer",
      "JobDescription": "We are looking for an experienced software developer...",
      "Duration": "Permanent",
      "Category": "IT",
      "JobType": "Full-time",
      "Remote/On-site": "Remote",
      "Client": "Tech Corp",
      "Location": "New York, NY",
      "RequirementID": 123,
      "DepartmentName": "Engineering",
      "CreatedDate": "2024-01-15T10:30:00",
      "AppliedDate": null,
      "ClientID": 45,
      "ApplicationStatus": "NA",
      "ViewDate": null,
      "CandidateRequirementActivityTxnId": 0,
      "TalentChannelID": 1001,
      "IsOnet": 0,
      "CountryShortName": "US",
      "StateShortName": "NY",
      "CityName": "New York"
    }
  ],
  "total_count": 50,
  "page_no": 1,
  "page_size": 10
}
```

### Health Check

**GET** `/health`

Checks the health of the API and database connection.

**Example Request:**
```bash
curl "http://localhost:8000/health"
```

**Example Response:**
```json
{
  "status": "healthy",
  "database": "connected",
  "cache": {
    "total_entries": 5,
    "active_entries": 5,
    "expired_entries": 0,
    "default_ttl": 300
  }
}
```

### Cache Statistics

**GET** `/api/cache/stats`

Returns cache statistics.

**Example Request:**
```bash
curl "http://localhost:8000/api/cache/stats"
```

### Clear Cache

**DELETE** `/api/cache/clear`

Clears all cached entries.

**Example Request:**
```bash
curl -X DELETE "http://localhost:8000/api/cache/clear"
```

## API Documentation

FastAPI automatically generates interactive API documentation:

- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

## Project Structure

```
Get_Recommendations_API/
├── main.py                 # FastAPI application and endpoints
├── database_service.py     # Database operations and stored procedure execution
├── db_pool.py             # Database connection pool manager
├── cache_manager.py       # Caching functionality
├── config.py              # Configuration management
├── requirements.txt       # Python dependencies
├── .env.example          # Example environment variables
└── README.md             # This file
```

## Key Features Explained

### Connection Pooling

The API uses a thread-safe connection pool to manage database connections efficiently. Connections are reused across requests, reducing overhead and improving performance.

### Caching

Responses are cached in memory with a configurable TTL (default: 5 minutes). This reduces database load for frequently requested candidate IDs.

### Key Mapping

The stored procedure returns data with database column names. The API automatically maps these to cleaner, more API-friendly names:

- `JobTitleText` → `Jobtitle`
- `RequirementJobDescription` → `JobDescription`
- `RequirementDuration` → `Duration`
- `CategoryName` → `Category`
- `JobTypeText` → `JobType`
- `RemoteOptionType` → `Remote/On-site`
- `ClientName` → `Client`
- `Location` → `Location`

### Async Operations

All database operations are performed asynchronously to ensure the API remains responsive under load.

## Stored Procedure Parameters

The stored procedure is called with the following constant parameters:

- `@PageNo`: 1
- `@PageSize`: 10
- `@JobActivityTypeID`: 0
- `@CandidateID`: Provided by the API request

## Error Handling

The API includes comprehensive error handling with specific exception types:

- **400 Bad Request**: Invalid parameters (e.g., invalid candidate_id)
- **500 Internal Server Error**: Database query errors or application errors
- **503 Service Unavailable**: Database connection failures (after retries)
- **504 Gateway Timeout**: Request or database operation timeout
- **429 Too Many Requests**: Rate limit exceeded

### Retry Logic

The API automatically retries transient database failures:
- **Retry Attempts**: Configurable via `DB_RETRY_ATTEMPTS` (default: 3)
- **Retry Delay**: Exponential backoff starting at `DB_RETRY_DELAY` seconds
- **Retryable Errors**: Connection timeouts, network issues, deadlocks, and other transient errors

## Logging

The API logs all operations at the INFO level. Logs include:
- Request details
- Database operations
- Cache hits/misses
- Errors and exceptions

## Testing

To test the API, you can use curl, Postman, or any HTTP client:

```bash
# Test health endpoint
curl http://localhost:8000/health

# Test recommendations endpoint
curl "http://localhost:8000/api/recommendations?candidate_id=1236"

# Test with cache disabled
curl "http://localhost:8000/api/recommendations?candidate_id=1236&use_cache=false"
```

## Deployment

### Docker Deployment

Create a `Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install ODBC Driver 18 for SQL Server
RUN apt-get update && apt-get install -y \
    curl apt-transport-https gnupg \
    && curl https://packages.microsoft.com/keys/microsoft.asc | apt-key add - \
    && curl https://packages.microsoft.com/config/debian/11/prod.list > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y msodbcsql18 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

Build and run:

```bash
docker build -t recommendations-api .
docker run -p 8000:8000 --env-file .env recommendations-api
```

### Systemd Service (Linux)

Create `/etc/systemd/system/recommendations-api.service`:

```ini
[Unit]
Description=Get Recommendations API
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/recommendations-api
Environment="PATH=/opt/recommendations-api/venv/bin"
ExecStart=/opt/recommendations-api/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl enable recommendations-api
sudo systemctl start recommendations-api
sudo systemctl status recommendations-api
```

### Windows Service

Use NSSM (Non-Sucking Service Manager) or similar tools to run as a Windows service.

### Load Balancer Configuration

When deploying behind a load balancer:
- Use Redis caching (`CACHE_TYPE=redis`) for shared cache across instances
- Configure health check endpoint: `/health`
- Set appropriate timeout values
- Use sticky sessions if needed (though not required with Redis cache)

## Monitoring

### Health Check Endpoint

Monitor the `/health` endpoint for service availability:

```bash
curl http://localhost:8000/health
```

Response includes:
- Service status
- Database connection status
- Cache statistics

### Logging

The API logs to stdout/stderr. Configure log aggregation:

**Structured Logging** (recommended for production):
- Use a logging service (e.g., ELK, Splunk, CloudWatch)
- Parse JSON logs if configured
- Monitor error rates and response times

**Key Metrics to Monitor**:
- Request rate and response times
- Database connection pool usage
- Cache hit/miss rates
- Error rates by type (4xx, 5xx)
- Rate limit violations

### Cache Statistics

Monitor cache performance:

```bash
curl http://localhost:8000/api/cache/stats
```

### Application Metrics

Consider adding:
- Prometheus metrics endpoint
- Request ID tracking
- Performance monitoring (APM tools)

## Troubleshooting

### Connection Issues

**Symptoms**: `Database connection error` or `Service unavailable`

**Solutions**:
1. Verify SQL Server is running and accessible
   ```bash
   # Test connection
   sqlcmd -S your_server -U your_user -P your_password
   ```
2. Check that ODBC Driver 18 for SQL Server is installed
   ```bash
   # Windows
   odbcinst -q -d
   
   # Linux
   odbcinst -q -d
   ```
3. Verify database credentials in `.env`
4. Check firewall settings and network connectivity
5. Verify connection pool settings (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`)
6. Check SQL Server connection limits

### ODBC Driver Issues

**Symptoms**: `DRIVER keyword syntax error` or driver not found

**Solutions**:
1. Verify driver name matches exactly (case-sensitive)
2. Check driver installation:
   ```bash
   # Windows
   odbcinst -q -d
   
   # Linux
   odbcinst -q -d
   ```
3. Download and install from: https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server
4. For Linux, ensure unixODBC is installed:
   ```bash
   sudo apt-get install unixodbc unixodbc-dev
   ```

### Timeout Issues

**Symptoms**: `504 Gateway Timeout` or `Request timed out`

**Solutions**:
1. Increase `REQUEST_TIMEOUT` in `.env` if queries are slow
2. Check database query performance
3. Verify connection pool isn't exhausted
4. Check network latency between API and database
5. Review stored procedure execution time

### Rate Limiting Issues

**Symptoms**: `429 Too Many Requests`

**Solutions**:
1. Increase `RATE_LIMIT_PER_MINUTE` in `.env`
2. Disable rate limiting: `RATE_LIMIT_ENABLED=false` (not recommended for production)
3. Implement client-side retry with exponential backoff
4. Use caching to reduce API calls

### Cache Issues

**Symptoms**: Cache not working or inconsistent results

**Solutions**:
1. **Memory Cache**: 
   - Cache is per-instance, not shared across multiple API instances
   - Use Redis for distributed caching
2. **Redis Cache**:
   - Verify Redis is running: `redis-cli ping`
   - Check Redis connection settings in `.env`
   - Monitor Redis memory usage
   - Check Redis logs for errors
3. Clear cache if needed:
   ```bash
   curl -X DELETE http://localhost:8000/api/cache/clear
   ```

### Performance Issues

**Symptoms**: Slow response times

**Solutions**:
1. Enable caching (`use_cache=true`)
2. Use Redis for distributed caching
3. Optimize database queries
4. Increase connection pool size
5. Check database indexes
6. Monitor database performance
7. Consider adding database read replicas

### Error: "No results. Previous SQL was not a query"

**Cause**: Stored procedure has PRINT statements or multiple result sets

**Solution**: Already handled in the code - should not occur with current implementation

### Error: "Object of type datetime is not JSON serializable"

**Cause**: Datetime objects not being serialized

**Solution**: Already handled in the code - datetime objects are automatically converted to ISO format strings

### Debugging Tips

1. **Enable Debug Logging**:
   ```python
   # In main.py or config
   logging.basicConfig(level=logging.DEBUG)
   ```

2. **Test Database Connection**:
   ```python
   from db_pool import get_db_pool
   import asyncio
   
   async def test():
       pool = get_db_pool()
       async with pool.get_connection() as conn:
           cursor = conn.cursor()
           cursor.execute("SELECT 1")
           print(cursor.fetchone())
   
   asyncio.run(test())
   ```

3. **Check Cache**:
   ```bash
   curl http://localhost:8000/api/cache/stats
   ```

4. **Monitor Logs**:
   - Check application logs for errors
   - Monitor database logs
   - Check Redis logs (if using Redis)

## License

[Your License Here]

## Support

For issues or questions, please contact [Your Contact Information]


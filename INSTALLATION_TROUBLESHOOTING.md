# Installation Troubleshooting Guide

## Issue: pydantic-core requires Rust compilation

If you encounter errors about Rust/Cargo not being found when installing dependencies, you have two options:

### Option 1: Install Rust (Recommended for Python 3.14+)

1. Download and install Rust from: https://rustup.rs/
2. After installation, restart your terminal/command prompt
3. Verify installation:
   ```bash
   cargo --version
   rustc --version
   ```
4. Try installing dependencies again:
   ```bash
   pip install -r requirements.txt
   ```

### Option 2: Use Pre-built Wheels (Easier)

If you're using Python 3.11 or 3.12, pre-built wheels should be available. For Python 3.14, you may need to:

1. Try installing without version constraints first:
   ```bash
   pip install fastapi uvicorn[standard] pyodbc python-dotenv pydantic pydantic-settings redis slowapi tenacity
   ```

2. Or use a Python version with better wheel support (3.11 or 3.12 recommended)

### Option 3: Install Only Essential Packages (Minimal Setup)

If you don't need Redis caching, you can install without Redis:

```bash
pip install fastapi uvicorn[standard] pyodbc python-dotenv pydantic pydantic-settings slowapi tenacity
```

Then set `CACHE_TYPE=memory` in your `.env` file.

## Common Installation Issues

### Issue: "Microsoft Visual C++ 14.0 or greater is required"

**Solution**: Install Microsoft C++ Build Tools:
- Download from: https://visualstudio.microsoft.com/visual-cpp-build-tools/
- Install "Desktop development with C++" workload

### Issue: ODBC Driver not found

**Solution**: Install ODBC Driver 18 for SQL Server:
- Windows: Download from Microsoft
- Linux: Follow instructions in README.md

### Issue: Permission errors

**Solution**: Use a virtual environment:
```bash
python -m venv venv
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
```


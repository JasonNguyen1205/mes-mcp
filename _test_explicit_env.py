"""Deep test: does MES_MCP_ES_ENABLED resolve with explicit .env path?"""
import os, dotenv

# Load the specific .env that has MES_MCP_ES_ENABLED=true
dot_path = '/home/jason_nguyen/mes-mcp/.env'
result = dotenv.load_dotenv(dot_path, override=True)
print(f"load_dotenv({dot_path!r}, override=True) -> {result}")

# Verify it's in os.environ now
val = os.environ.get('MES_MCP_ES_ENABLED')
print(f"os.environ[MES_MCP_ES_ENABLED] = {val!r}")

# Now test ESSettings with explicit _env_file parameter
from mes_mcp.mining.es import ESSettings

# Try passing .env explicitly
s1 = ESSettings(_env_file=dot_path)
print(f"\nESSettings(_env_file={dot_path!r}).enabled = {s1.enabled}")

# Also try with None (should still pick up from os.environ if env_prefix works)
s2 = ESSSettings()
print(f"ESSettings().enabled = {s2.enabled}")

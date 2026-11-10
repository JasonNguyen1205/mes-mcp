"""Test: does MES_MCP_ES_ENABLED resolve in real MES MCP settings flow?"""
import os, sys

# First load dotenv like AppSettings.load_settings() does
from dotenv import load_dotenv as _load_dotenv
_load_dotenv(override=False)
print(f"After load_dotenv(override=False):")
print(f"  MES_MCP_ES_ENABLED in env: {os.environ.get('MES_MCP_ES_ENABLED', '(NOT SET)')}")

# Now also set it explicitly (simulating user adding to .env and setting at runtime)
os.environ['MES_MCP_ES_ENABLED'] = 'true'
print(f"\nAfter explicit os.environ set:")
print(f"  MES_MCP_ES_ENABLED in env: {os.environ.get('MES_MCP_ES_ENABLED')}")

# Now import AppSettings which calls load_dotenv again
from mes_mcp.config import load_settings, AppSettings
app = load_settings()
print(f"\nAppSettings.MES_MCP_ES_ENABLED = {getattr(app, 'MES_MCP_ES_ENABLED', '(not on AppSettings)')}")

# Check if there's a MES_MCP_ES_ prefix settings class or nested config
for attr in dir(app):
    if 'es' in attr.lower() and not attr.startswith('_'):
        print(f"  {attr} = {getattr(app, attr)}")

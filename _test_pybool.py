"""Minimal test of Pydantic Settings env_prefix with boolean."""
import os, sys

# Clear any cached dotenv state
for k in list(os.environ.keys()):
    if 'MES_MCP' in k:
        del os.environ[k]

os.environ['MES_MCP_ES_ENABLED'] = 'true'
print(f"env has MES_MCP_ES_ENABLED={os.environ.get('MES_MCP_ES_ENABLED')}")

from pydantic_settings import BaseSettings, SettingsConfigDict

class S(BaseSettings):
    model_config = {"env_prefix": "MES_MCP_ES_"}
    es_url: str = "http://localhost:9200"
    enabled: bool = False  # should resolve to MES_MCP_ES_ENABLED

s = S()
print(f"S.enabled={s.enabled} (expected True)")
if s.enabled is not True:
    print("BUG: env_prefix didn't work for boolean field")
else:
    print("OK")

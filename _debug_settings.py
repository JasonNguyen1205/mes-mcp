"""Debug Pydantic Settings env resolution."""
import os

os.environ['MES_MCP_ES_ENABLED'] = 'true'
os.environ['ES_URL'] = 'http://localhost:9200'  # fallback test

from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

print("=== env vars ===")
for k in sorted(os.environ):
    if 'MES_MCP_ES_ENABLED' in k or 'ES_URL' in k:
        print(f"  {k}={os.environ[k]}")

# Test 1: prefix from model_config dict
class S1(BaseSettings):
    model_config = {"env_prefix": "MES_MCP_ES_"}
    enabled: bool = False

s1 = S1()
print(f"\nS1 (model_config=dict) enabled={s1.enabled}")

# Test 2: env_prefix from SettingsConfigDict
class S2(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MES_MCP_ES_")
    enabled: bool = False

s2 = S2()
print(f"S2 (model_config=ConfigDict) enabled={s2.enabled}")

# Test 3: no prefix, just uppercase field name
class S3(BaseSettings):
    MES_MCP_ES_ENABLED: bool = False
    # This should match env var exactly when there's no prefix

os.environ['MES_MCP_ES_ENABLED'] = 'true'
s3 = S3()
print(f"S3 (field=MES_MCP_ES_ENABLED) enabled={s3.MES_MCP_ES_ENABLED}")

# Test 4: use Field to explicitly set env var name
from pydantic import Field as PyField

class S4(BaseSettings):
    MES_MCP_ES_ENABLED: bool = PyField(default=False, alias="MES_MCP_ES_ENABLED")
    model_config = SettingsConfigDict(populate_by_name=True)

s4 = S4()
print(f"S4 (Field with alias) enabled={s4.MES_MCP_ES_ENABLED}")

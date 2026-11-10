from pydantic_settings import BaseSettings, SettingsConfigDict

class S(BaseSettings):
    es_url: str = "http://localhost:9200"
    enabled: bool = False
    model_config = {"env_prefix": "MES_MCP_ES_"}

# Test with double-underscore variant
import os
os.environ["MES_MCP_ES__ENABLED"] = "true"  # Note the extra underscore
s = S()
print(f"With MES_MCP_ES__ENABLED=true: enabled={s.enabled}")

del os.environ["MES_MCP_ES__ENABLED"]
os.environ["MES_MCP_ES_ENABLED"] = "true"
s2 = S()
print(f"With MES_MCP_ES_ENABLED=true:   enabled={s2.enabled}")

# Also test without prefix
class S2(BaseSettings):
    es_url: str = "http://localhost:9200"
    ENABLED: bool = False  # uppercase field name with no prefix

os.environ["MES_MCP_ES_ENABLED"] = "true"
s3 = S2()
print(f"With no prefix, field=ENABLED: enabled={s3.ENABLED}")

"""Debug env resolution — where does 'enabled' come from?"""
import os, pydantic_settings

os.environ['MES_MCP_ES_ENABLED'] = 'true'

# Check what Pydantic Settings actually sees
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic_settings.sources import EnvSettingsSource

class S(BaseSettings):
    enabled: bool = False
    model_config = {"env_prefix": "MES_MCP_ES_"}

s = S()

# Check the source dict
source = EnvSettingsSource(S)
print(f"Env vars for this class:")
for k, v in sorted(source.settings_dict.items()):
    print(f"  {k}={v!r}")

print(f"\nS.enabled = {s.enabled}")
print(f"os.environ['MES_MCP_ES_ENABLED'] = {os.environ.get('MES_MCP_ES_ENABLED')}")

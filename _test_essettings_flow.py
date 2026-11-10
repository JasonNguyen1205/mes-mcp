"""Test: does ESSettings pick up MES_MCP_ES_ENABLED in real flow?"""
import os

# Load dotenv like AppSettings.load_settings() does
from dotenv import load_dotenv as _load_dotenv
_load_dotenv(override=False)

# Also set explicitly (in case .env didn't have it or was loaded before our script's .env)
os.environ['MES_MCP_ES_ENABLED'] = 'true'
print(f"os.environ[MES_MCP_ES_ENABLED] = {os.environ.get('MES_MCP_ES_ENABLED')!r}")

# Now import ESSettings from the real module (not creating a new instance in this file)
from mes_mcp.mining.es import ESSettings, MiningElasticsearchClient

s = ESSettings()
print(f"\nESSettings().enabled = {s.enabled} (expected True)")
print(f"ESSettings().es_url = {s.es_url}")

# Also test: what if we force it with the actual field name?
class TestSettings(BaseSettings):
    enabled: bool = False

from pydantic_settings import BaseSettings, SettingsConfigDict
TestWithPrefix = type('TestWithPrefix', (BaseSettings,), {
    'enabled': False,
    '__module__': __name__,
    'model_config': SettingsConfigDict(env_prefix='MES_MCP_ES_')
})

twp = TestWithPrefix()
print(f"\nDynamic class with env_prefix='MES_MCP_ES_' -> enabled = {twp.enabled}")

# Also test: what does Pydantic actually see?
from pydantic_settings import SettingsSourceCallable, get_pydantic_field_schema
import inspect

# Check the model fields for aliases
print(f"\nESSettings.model_fields:")
for name, info in ESSettings.model_fields.items():
    print(f"  {name}: alias={info.alias}, validation_alias={info.validation_alias}")

"""Test: does Pydantic Settings env_prefix handle bool 'true'/'True'?"""
import os, sys

os.environ['MES_MCP_ES_ENABLED'] = 'true'
print(f"os.environ[MES_MCP_ES_ENABLED] = {os.environ.get('MES_MCP_ES_ENABLED')!r}")

from pydantic_settings import BaseSettings, SettingsConfigDict

class ESSettings(BaseSettings):
    es_url: str = "http://localhost:9200"
    enabled: bool = False
    index_prefix: str = "mining"

    model_config = {"env_prefix": "MES_MCP_ES_"}

settings = ESSettings()
print(f"\nESSettings.enabled = {settings.enabled}")
print(f"Expected: True")

# Also test without prefix — field name must match exactly
class DirectSettings(BaseSettings):
    MES_MCP_ES_ENABLED: bool = False
    model_config = {"env_prefix": ""}

direct = DirectSettings()
print(f"\nDirectSettings.MES_MCP_ES_ENABLED = {direct.MES_MCP_ES_ENABLED}")

# Also test with explicit populate_by_name
class PopulatedSettings(BaseSettings):
    enabled: bool = Field(default=False, alias="MES_MCP_ES_ENABLED")
    model_config = SettingsConfigDict(env_prefix="", populate_by_name=True)

from pydantic import Field
pop = PopulatedSettings()
print(f"\nPopulatedSettings (alias 'MES_MCP_ES_ENABLED') = {pop.enabled}")

# Also test: what if MES_MCP_ES is also set? Does prefix consume it?
os.environ['MES_MCP_ES'] = 'some_value'  # weird but possible
s2 = ESSettings()
print(f"\nWith MES_MCP_ES='some_value', enabled = {s2.enabled}")

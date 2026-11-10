"""Workaround tests for MES_MCP_ES_ENABLED boolean resolution."""
import os, tempfile
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field as F

# Setup: ensure the env var is set
os.environ['MES_MCP_ES_ENABLED'] = 'true'
print(f"os.environ[MES_MCP_ES_ENABLED] = {os.environ.get('MES_MCP_ES_ENABLED')!r}")

# Approach 1: Use explicit alias on the field, NO prefix
class S1(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='')
    enabled: bool = F(default=False, validation_alias='MES_MCP_ES_ENABLED')

print(f"\n1. Field alias (no prefix): {S1().enabled}")

# Approach 2: env_file with explicit field name
tf = tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False)
tf.write('ENABLED=true\n')
tf.close()
class S2(BaseSettings):
    model_config = SettingsConfigDict(env_file=tf.name, env_prefix='')
    enabled: bool = False
print(f"2. env_file with 'ENABLED': {S2().enabled}")

# Approach 3: Use env_alias (pydantic-settings >= 2.3)
class S3(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MES_MCP_ES_')
    enabled: bool = F(default=False, validation_alias='MES_MCP_ES_ENABLED')
print(f"3. env_prefix + explicit alias: {S3().enabled}")

# Approach 4: Use str type instead of bool — parse manually
class S4(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MES_MCP_ES_')
    enabled_raw: str = 'false'
    
    @property
    def enabled(self) -> bool:
        return self.enabled_raw.lower() in ('true', '1', 'yes', 'on')

print(f"4. str workaround: {S4().enabled}")

# Approach 5: Check if there's a _bool_field_type or similar config
# Pydantic v2 boolean env resolution uses "str_to_bool" — check what it does with 'true'
from pydantic_settings.sources import EnvSettingsSource, SettingsError
import inspect

# Get the source that would handle this for our class
class TestClass(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='TEST_')
    my_val: bool = False

source = EnvSettingsSource(TestClass)
settings_dict = source.settings_dict
print(f"\n5. EnvSettingsSource dict keys: {list(settings_dict.keys())[:10]}")
for k in settings_dict:
    if 'MY' in k.upper():
        print(f"   {k} = {settings_dict[k]!r}")

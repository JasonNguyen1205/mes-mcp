"""Comprehensive Pydantic Settings test — isolate the bug."""
import os, tempfile
from pydantic_settings import BaseSettings, SettingsConfigDict

# 1) Basic env var resolution (no prefix)
os.environ['TEST_VAR'] = 'from_env'
class S1(BaseSettings):
    model_config = {}
    test_var: str = 'default'
print(f"1. No prefix, field matches: {S1().test_var!r}  # expected 'from_env'")

# 2) env_file resolution
tf = tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False)
tf.write('TEST_VAR=from_file\n')
tf.close()
class S2(BaseSettings):
    model_config = SettingsConfigDict(env_file=tf.name)
    test_var: str = 'default'
print(f"2. env_file: {S2().test_var!r}  # expected 'from_file'")

# 3) env_prefix with string field
os.environ['MY_STR'] = 'from_env'
class S3(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MY_')
    my_str: str = 'default'
print(f"3. env_prefix + str: {S3().my_str!r}  # expected 'from_env'")

# 4) env_prefix with bool field — THE BUG CASE
os.environ['MY_BOOL'] = 'true'
class S4(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MY_')
    my_bool: bool = False
print(f"4. env_prefix + bool=true: {S4().my_bool}  # expected True")

# 5) Exact ESSettings pattern
os.environ['MES_MCP_ES_ENABLED'] = 'true'
class S5(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MES_MCP_ES_')
    enabled: bool = False
print(f"5. MES_MCP_ES_PREFIX + bool=true: {S5().enabled}  # expected True")

# 6) No prefix, exact field name
class S6(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='')
    MES_MCP_ES_ENABLED: bool = False
print(f"6. No prefix, exact name: {S6().MES_MCP_ES_ENABLED}  # expected True")

# 7) Field with explicit alias (validation_alias)
from pydantic import Field as F
class S7(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='')
    enabled: bool = F(default=False, validation_alias='MES_MCP_ES_ENABLED')
print(f"7. Explicit alias: {S7().enabled}  # expected True")

# 8) str type to parse manually (workaround)
class S8(BaseSettings):
    model_config = SettingsConfigDict(env_prefix='MY_')
    my_bool_raw: str = 'false'
print(f"8. Raw str field: {S8().my_bool_raw!r}  # expected 'true'")

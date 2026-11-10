from pydantic_settings import BaseSettings

class S(BaseSettings):
    enabled: bool = False
    model_config = {"env_prefix": "MES_MCP_ES_"}

s = S()
print(f"enabled={s.enabled} type={type(s.enabled)}")

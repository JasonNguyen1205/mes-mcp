#!/usr/bin/env python3
"""Quick test — does ESSettings pick up MES_MCP_ES_ENABLED from .env?"""

import os
print(f"Before load_dotenv: MES_MCP_ES_ENABLED={os.environ.get('MES_MCP_ES_ENABLED', 'NOT SET')}")

from dotenv import load_dotenv
load_dotenv()  # loads .env in cwd

print(f"After load_dotenv:  MES_MCP_ES_ENABLED={os.environ.get('MES_MCP_ES_ENABLED', 'NOT SET')}")

class _Settings:
    pass

# Pydantic BaseSettings with env_prefix
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    es_url: str = "http://localhost:9200"
    enabled: bool = False
    model_config = {"env_prefix": "MES_MCP_ES_"}

s = Settings()
print(f"enabled={s.enabled}  es_url={s.es_url}")
assert s.enabled is True, f"BUG: expected enabled=True but got {s.enabled}"
print("OK — env var loaded correctly")

#!/usr/bin/env python3
"""Debug: does load_dotenv actually set the variable?"""

import os
print(f"Before load_dotenv: MES_MCP_ES_ENABLED={os.environ.get('MES_MCP_ES_ENABLED', 'NOT SET')}")

from dotenv import load_dotenv
load_dotenv()  # loads .env in cwd

print(f"After load_dotenv:  MES_MCP_ES_ENABLED={os.environ.get('MES_MCP_ES_ENABLED', 'NOT SET')}")

# Also check what's actually in the env file
with open(".env") as f:
    for line in f:
        if "ES_" in line or "ES" in line and "ENABLED" in line:
            print(f".env has: {line.strip()}")

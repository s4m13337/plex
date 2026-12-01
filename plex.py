import importlib
import json
import os
import pkgutil
import sys
import tools
import urllib.request
import config
from stash import *

chat_url = getattr(config, "CHAT_URL", "http://localhost:9931/v1/chat/completions")
username = getattr(config, "USERNAME", "USER").upper()

toolbox = {}
for _, module_name, _ in pkgutil.iter_modules(tools.__path__):
    toolbox[module_name] = importlib.import_module(f"tools.{module_name}")

tools_schema = []
for tool in toolbox:
    tools_schema.append(toolbox[tool].schema)

# To be loaded from file later
system_prompt = """
You are a helpful assistant. Your job is to answer user's queries precisely.
"""

messages = [{"role": "system", "content": system_prompt}]
mode = "chat"

while True:
    skip_rest = False
    if mode == "chat":
        user_input = input(f"{username}\t>>> ")
        print("PLEX\t>>> ", end="")

        if(user_input == "/quit"):
            print("Goodbye! See you soon")
            sys.exit(0)

        messages.append({"role": "user", "content": user_input})

    payload = json.dumps({"messages": messages, "tools": tools_schema, "stream": True}).encode("utf-8")
    r = urllib.request.Request(
        url=chat_url,
        method="POST",
        headers={"Content-Type": "application/json"},
        data=payload
    )

    assistant_content = ""
    tool_calls = {}
    try:
        with urllib.request.urlopen(r) as response:
            for raw_line in response:
                status, data = parse_sse_line(raw_line)
                if status == "continue": continue
                if status == "break": break

                choice = data.get("choices")[0]
                if choice.get("finish_reason") == "stop": break

                delta = choice.get("delta")
                
                tool_calls_stream = delta.get("tool_calls")
                if tool_calls_stream: parse_tool_calls_stream(tool_calls_stream, tool_calls)

                if choice.get("finish_reason") == "tool_calls":
                    collect_tool_call_messages(toolbox, tool_calls, messages)
                    mode = "tool_call" # Switch to tool call mode to prevent user input in next iteration
                    skip_rest = True # Flag to skip the rest of outer loop
                    break

                content = delta.get("content")
                if content:
                    print(content, end="", flush=True)
                    assistant_content += delta["content"]
                    
    except Exception as e:
        print(e)
        sys.exit()

    if skip_rest == True:
        continue

    print("") # Insert a new line
    messages.append({"role": "assistant", "content": assistant_content})
    mode = "chat"

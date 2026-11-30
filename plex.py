import dotenv
import importlib
import json
import os
import pkgutil
import requests
import sys
import tools

dotenv.load_dotenv()
base_url = os.environ.get("BASE_URL", "http://localhost:9931/v1")
username = os.environ.get("USERNAME", "USER").upper()

toolbox = {}
for _, module_name, _ in pkgutil.iter_modules(tools.__path__):
    toolbox[module_name] = importlib.import_module(f"tools.{module_name}")

tools_schema = []
for tool in toolbox:
    tools_schema.append(toolbox[tool].schema)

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

    payload = {"messages": messages, "tools": tools_schema, "stream": True}
    r = requests.post(base_url + "/chat/completions", json=payload, stream=True)

    assistant_content = ""
    tool_calls = {}
    for line in r.iter_lines(decode_unicode=True):

        if not line.startswith("data: "):
            continue

        event = line[5:].strip()
        if event == "[DONE]":
            break
        
        data = json.loads(event)

        choice = data["choices"][0]
        if choice["finish_reason"] == "stop":
            break

        delta = choice["delta"]

        tool_calls_stream = delta.get("tool_calls")
        if tool_calls_stream:
            for i, tool_call in enumerate(tool_calls_stream):
                if i not in tool_calls:
                    tool_calls[i] = {"id": "", "name": "", "args": ""}
                fn = tool_call.get("function")
                if fn.get("name"):
                    tool_calls[i]["id"] = tool_call.get("id")
                    tool_calls[i]["name"] = fn.get("name")
                if fn.get("arguments"):
                    tool_calls[i]["args"] += fn.get("arguments")

        if choice.get("finish_reason") == "tool_calls":
            for i in tool_calls.values():
                fn = toolbox[i["name"]]
                args = i["args"]
                result = fn.run(args)
                messages.append({"role": "tool", "tool_call_id": i["id"], "content": result})
            mode = "tool_call"
            skip_rest = True
            break

        content = delta.get("content")
        if content:
            print(content, end="", flush=True)
            assistant_content += delta["content"]

    if skip_rest == True:
        continue

    print("") # Insert a new line
    messages.append({"role": "assistant", "content": assistant_content})
    mode = "chat"

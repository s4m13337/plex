import importlib
import json
import os
import pkgutil
import sys
import tools
import urllib.request

def load_env():
    env = {}
    try:
        with open(".env", "r") as file:
            for line in file:
                k, v = line.strip().split("=", maxsplit=1)
                env[k] = v
        return env
    except Exception as e:
        print(e)
        sys.exit()

env = load_env()
chat_url = env.get("CHAT_URL", "http://localhost:9931/v1/chat/completions")
username = env.get("USERNAME", "USER").upper()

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
                line = raw_line.decode("utf-8").strip()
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
                    
    except Exception as e:
        print(e)
        sys.exit()

    if skip_rest == True:
        continue

    print("") # Insert a new line
    messages.append({"role": "assistant", "content": assistant_content})
    mode = "chat"

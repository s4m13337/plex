import json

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

def parse_sse_line(raw_line):
    line = raw_line.decode("utf-8").strip()
    status = "ok"
    delta = None
    if not line.startswith("data: "):
        status = "continue"
        return status, delta
    
    event = line[5:].strip()

    if event == "[DONE]":
        status = "break"
        return status, delta
    
    data = json.loads(event)
    return status, data

def parse_tool_calls_stream(tool_calls_stream, tool_calls):
    for i, tool_call in enumerate(tool_calls_stream):
        if i not in tool_calls:
            tool_calls[i] = {"id": "", "name": "", "args": ""}
        fn = tool_call.get("function")
        if fn.get("name"):
            tool_calls[i]["id"] = tool_call.get("id")
            tool_calls[i]["name"] = fn.get("name")
        if fn.get("arguments"):
            tool_calls[i]["args"] += fn.get("arguments")

def collect_tool_call_messages(toolbox, tool_calls, messages):
    for i in tool_calls.values():
        fn = toolbox[i["name"]]
        args = i["args"]
        result = fn.run(args)
        messages.append({"role": "tool", "tool_call_id": i["id"], "content": result})


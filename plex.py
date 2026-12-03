import importlib
import json
import os
import pkgutil
import re
import readline
import sqlite3
import signal
import sys
import tools
import urllib.request
import config
from stash import *

signal.signal(signal.SIGINT, handle_sigint)

chat_url = getattr(config, "CHAT_URL", "http://localhost:9931/v1/chat/completions")
username = getattr(config, "USERNAME", "USER").upper()
db_name = getattr(config, "DB_NAME", "plex.db")

con = sqlite3.connect(db_name)
con.execute("PRAGMA foreign_keys = ON")
cur = con.cursor()

toolbox = {}
for _, module_name, _ in pkgutil.iter_modules(tools.__path__):
    toolbox[module_name] = importlib.import_module(f"tools.{module_name}")

tools_schema = []
for tool in toolbox:
    tools_schema.append(toolbox[tool].schema)

system_prompt = read_prompt("system.org")

messages = [{"role": "system", "content": system_prompt}]
state = {
    "db": con, # Database connection handle
    "mode": "chat", # Check if the current iteration is in chat mode or tool call mode
    "new_chat_q": True, # Flag to check if current chat is new or restored via /load
    "conv_id": None, # Keep track of the loaded conversation ID
    "messages": [{"role": "system", "content": read_prompt("system.org")}],
    "username": username,
    "skip_rest": False
}


mode = "chat"     
new_chat_q = True 
conv_id = None    

while True:
    state["skip_rest"] = False
    if mode == "chat":
        cmd = input(f"{username}\t>>> ")
        print("PLEX\t>>> ", end="", flush=True)
        
        if "/new"    == cmd: cmd_new(state); continue
        if "/help"   == cmd: cmd_help(); continue
        if "/exit"   == cmd or "/quit" == cmd : cmd_exit()
        if "/delete" == cmd: cmd_delete(state); continue
        if "/load"   == cmd: cmd_load(state); continue
        if "/rename" == cmd: cmd_rename(state); continue    
        
        if new_chat_q:
            title = user_input[:32] + "..."
            conv_id = db_insert_conv(con, title)
            db_insert_message(con, conv_id, messages[0])
            new_chat_q = False

        if user_input == "/compact":
            user_input = read_prompt("compact.org")
            user_message = {"role": "user", "content": user_input}
            messages.append(user_message)
            payload = json.dumps({"messages": messages}).encode("utf-8")
            r = urllib.request.Request(
                url=chat_url,
                method="POST",
                headers={"Content-Type": "application/json"},
                data=payload
            )
            with urllib.request.urlopen(r) as response:
                print(json.load(response))
            sys.exit(0)
            

        user_message = {"role": "user", "content": user_input}
        db_insert_message(con, conv_id, user_message)
        messages.append(user_message)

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
                    collect_tool_call_messages(toolbox, tool_calls, con, conv_id, messages)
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

    if state["skip_rest"] == True:
        continue

    print("") # Insert a new line
    assistant_message = {"role": "assistant", "content": assistant_content}
    db_insert_message(con, conv_id, assistant_message)
    messages.append(assistant_message)
    mode = "chat"

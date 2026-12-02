import importlib
import json
import os
import pkgutil
import re
import sqlite3
import sys
import tools
import urllib.request
import config
from stash import *

chat_url = getattr(config, "CHAT_URL", "http://localhost:9931/v1/chat/completions")
username = getattr(config, "USERNAME", "USER").upper()
db_name = getattr(config, "DB_NAME", "plex.db")

con = sqlite3.connect(db_name)
cur = con.cursor()

toolbox = {}
for _, module_name, _ in pkgutil.iter_modules(tools.__path__):
    toolbox[module_name] = importlib.import_module(f"tools.{module_name}")

tools_schema = []
for tool in toolbox:
    tools_schema.append(toolbox[tool].schema)

system_prompt = read_system_prompt("system.org")

messages = [{"role": "system", "content": system_prompt}]
mode = "chat"
new_chat_q = True
while True:
    skip_rest = False
    if mode == "chat":
        user_input = input(f"{username}\t>>> ")
        print("PLEX\t>>> ", end="")

        if user_input == "/help":
            print_help()
            continue

        if user_input == "/quit" :
            print("Goodbye! See you soon")
            sys.exit(0)

            
        if user_input == "/delete" :
            conversations = db_load_conv_list(con)
            if not conversations: continue
            while True:
                conv_choice = input(f"Select conversation(s): ").strip()

                if conv_choice == "all":
                    db_delete_conv(con, "all")
                    print("Deleted all conversations")
                    break

                match_single = re.fullmatch(r"(\d+)", conv_choice)
                if match_single:
                    i = int(match_single.groups()[0])
                    if 1 <= i <= len(conversations):
                        db_delete_conv(con, conversations[i-1][0])
                        print(f"Deleted conversation {i}.")
                        break
                    else:
                        print("Invalid choice")
                        continue

                match_range = re.fullmatch(r"(\d+)\s*-\s*(\d+)", conv_choice)
                if match_range:
                    (start, end) = map(int, match_range.groups())
                    if 1 <= start and end <= len(conversations):
                        for i in range(start, end+1):
                            db_delete_conv(con, conversations[i-1][0])
                        print(f"Deleting conversations from {start} to {end}")
                        break
                    else:
                        print("Invalid choice")
                        continue

                match_list = re.fullmatch(r"\d+(?:\s*,\s*\d+)+", conv_choice)    
                if match_list:
                    items = conv_choice.split(",")
                    for i in items:
                        if 1 <= int(i) <= len(conversations):
                            db_delete_conv(con, conversations[int(i)-1][0])
                            print(f"Deleted conversation {i}")
                        else:
                            print(f"Conversation {i} not found. Skipping.")
                    break        
            continue

        if user_input == "/load" :
            # query conversations table
            conversations = db_load_conv_list(con)
            if not conversations: continue
            
            while True:
                try:
                    conv_choice = int(input(f"Select conversation [1-{len(conversations)}]: "))
                    if 1 <= conv_choice <= len(conversations): break
                    print(f"Choice must be in range [1-{len(conversations)}].")
                except Exception as e:
                    print("Enter valid choice")

            conv_selected = conversations[conv_choice-1]
            conv_id = conv_selected[0]
            
            # reconstruct conversation
            conv_body = cur.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at, id", (conv_id,)).fetchall()
            messages = []
            clear_screen()
            for b in conv_body:
                body = json.loads(b[2])
                messages.append(body)
                role = body["role"]
                if role == "user":
                    print(f"{username}\t>>> {body["content"]}")
                if (role == "assistant" and body["content"] != None):
                    print(f"PLEX\t>>> {body["content"]}")
                
            new_chat_q = False
            continue

        if new_chat_q:
            title = user_input[:32] + "..."
            conv_id = db_insert_conv(con, title)
            db_insert_message(con, conv_id, messages[0])
            new_chat_q = False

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

    if skip_rest == True:
        continue

    print("") # Insert a new line
    assistant_message = {"role": "assistant", "content": assistant_content}
    db_insert_message(con, conv_id, assistant_message)
    messages.append(assistant_message)
    mode = "chat"

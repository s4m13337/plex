import json
import os
import re
import sys

def clear_screen():
    os.system("clear")

def handle_sigint(signum, frame):
    print("\nPLEX\t>>> Bye, see you soon!")
    sys.exit(0)

def db_load_conv_list(con):
    cur = con.cursor()
    res = cur.execute("SELECT * FROM conversations")
    conversations = res.fetchall()
    if not conversations:
        print("No conversations found")
    else:
        print("List of saved conversations")
        for i, conv in enumerate(conversations):
            print(f"{i+1} - {conv[1]}")
    return conversations
            

def db_insert_conv(con, title):
    cur = con.cursor()
    res = cur.execute("INSERT INTO conversations (title) VALUES(?)", (title,))
    con.commit()
    return res.lastrowid

def db_update_conv(con, conv_id, title):
    cur = con.cursor()
    res = cur.execute(
        "UPDATE conversations SET title = ? WHERE id = ?",
        (title, conv_id)
    )
    con.commit()

def db_insert_message(con, conv_id, message):
    cur = con.cursor()
    cur.execute(
        "INSERT INTO messages (conversation_id, body) VALUES (?, ?)",
        (conv_id, json.dumps(message))
    )
    con.commit()

def db_delete_conv(con, conv_id):
    cur = con.cursor()
    if conv_id == "all":
        cur.execute("DELETE FROM conversations")
    else:
        cur.execute(
            "DELETE FROM conversations WHERE id = ?",
            (conv_id,)
        )
    con.commit()
    
def read_prompt(filename):
    with open(filename, "r", encoding="utf-8") as f:
        return f.read()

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

def collect_tool_call_messages(toolbox, tool_calls, con, conv_id, messages):
    assistant_tool_calls = []
    for i in tool_calls.values():
        assistant_tool_calls.append({
            "id": i["id"],
            "type": "function",
            "function": {
                "name": i["name"],
                "arguments": i["args"]
            }
        })
    assistant_tool_calls_message = {"role": "assistant", "content": None, "tool_calls": assistant_tool_calls}
    messages.append(assistant_tool_calls_message)
    db_insert_message(con, conv_id, assistant_tool_calls_message)

    for i in tool_calls.values():
        fn = toolbox[i["name"]]
        args = i["args"]
        result = fn.run(args)
        tool_message = {"role": "tool", "tool_call_id": i["id"], "content": result}
        messages.append(tool_message)
        db_insert_message(con, conv_id, tool_message)

######################################
# Functions for handling user inputs #
######################################

def cmd_new(state):
    state["new_chat_q"] = True
    state["conv_id"] = None
    state["messages"] = [{
        "role": "system",
        "content": read_prompt("system.org")
    }]
    state["skip_rest"] = True
    clear_screen()
    

def cmd_help():
    print("""
    /exit   - Exit PLEX
    /help   - Print this help
    /delete - Delete a conversation
    /load   - Load a previous conversation
    /new    - Start a new conversation
    /rename - Rename current conversation
    /quit   - Quit PLEX (Same as /exit)
""")

def cmd_exit():
    print("Goodbye! See you soon")
    sys.exit(0)

def cmd_delete(state):
    con = state["db"]
    conv_list = db_load_conv_list(con)
    if not conv_list: return
    while True:
        conv_choice = input(f"Select conversation(s): ").strip()
        if "/back" == conv_choice: break
                
        if "all" == conv_choice:
            db_delete_conv(con, "all")
            print("All conversations deleted successfully")
            break

        match_single = re.fullmatch(r"(\d+)", conv_choice)
        if match_single:
            i = int(match_single.groups()[0])
            if 1 <= i <= len(conv_list):
                db_delete_conv(con, conv_list[i-1][0])

                print(f"Deleted conversation {i} successfully.")
                break
            else:
                print("Invalid choice")
                continue

        match_range = re.fullmatch(r"(\d+)\s*-\s*(\d+)", conv_choice)
        if match_range:
            (start, end) = map(int, match_range.groups())
            if 1 <= start and end <= len(conv_list):
                for i in range(start, end+1):
                    db_delete_conv(con, conv_list[i-1][0])
                    print(f"Deleting conversations from {start} to {end}")
                    break
            else:
                print("Invalid choice")
                continue

        match_list = re.fullmatch(r"\d+(?:\s*,\s*\d+)+", conv_choice)    
        if match_list:
            items = conv_choice.split(",")
            for i in items:
                if 1 <= int(i) <= len(conv_list):
                    db_delete_conv(con, conv_list[int(i)-1][0])
                    print(f"Deleted conversation {i} successfully.")
                else:
                    print(f"Conversation {i} not found. Skipping.")
            break
    return

def cmd_load(state):
    con = state["db"]
    conv_list = db_load_conv_list(con)
    if not conv_list: return
    while True:
        try:
            conv_choice = int(input(f"Select conversation [1-{len(conv_list)}]: "))
            if 1 <= conv_choice <= len(conv_list): break
            print(f"Choice must be in range [1-{len(conv_list)}].")
        except Exception as e:
            print("Enter valid choice")

    conv_selected = conv_list[conv_choice-1]
    state["conv_id"] = conv_selected[0]
            
    # Reconstruct conversation
    cur = con.cursor()
    conv_body = cur.execute(
        "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at, id",
        (state["conv_id"],)
    ).fetchall()
    messages = state["messages"]
    messages.clear()
    clear_screen()
    for b in conv_body:
        body = json.loads(b[2])
        messages.append(body)
        role = body["role"]
        if role == "user":
            print(f"{state["username"]}\t>>> {body["content"]}")
        if (role == "assistant" and body["content"] != None):
            print(f"PLEX\t>>> {body["content"]}")
            
    state["new_chat_q"] = False
    return

def cmd_rename(state):
    if not state["conv_id"]:
        print("Please start a conversation")
        return
    new_title = input("Enter a new title for current conversation: ")
    db_update_conv(state["db"], state["conv_id"], new_title)
    print("Conversation title has been updated")
    return

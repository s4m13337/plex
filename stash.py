import json
import os

def clear_screen():
    os.system("clear")

def print_help():
    print("""
    /help   - Print this help
    /delete - Delete a conversation
    /load   - Load a previous conversation
    /quit   - Quit PLEX
""")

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
    
def read_system_prompt(filename):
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

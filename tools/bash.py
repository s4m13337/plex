import subprocess
import json

schema = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a shell command and return its output",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The shell command to run"
                }
            },
            "required": ["command"]
        }
    }
}

def run(params):
    # shell=True makes the command to run through an independent shell
    # capture_output=True captures the output to a buffer instead of printing it to terminal
    # text=True returns the captured output as text instead of bytes
    command = json.loads(params)["command"]
    result = subprocess.run(command, shell=True, capture_output=True, text=True)
    return result.stdout + result.stderr

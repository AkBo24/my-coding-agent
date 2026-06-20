import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()
client = OpenAI()

YOU_COLOR = "\u001b[94m"
ASSISTANT_COLOR = "\u001b[93m"
RESET_COLOR = "\u001b[0m"


def resolve_abs_path(path_str: str) -> Path:
    """
    Resolves relative paths to absolute paths.
    e.g., file.py -> /Users/you/project/file.py
    """
    path = Path(path_str).expanduser()
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    return path


def read_file_tool(filename: str) -> Dict[str, Any]:
    """
    Gets the full content of a file provided by the user.
    :param filename: The name of the file to read.
    :return: The full content of the file.
    """
    full_path = resolve_abs_path(filename)
    print(full_path)
    with open(str(full_path), "r") as f:
        content = f.read()
    return {
        "file_path": str(full_path),
        "content": content,
    }


def list_files_tool(path: str) -> Dict[str, Any]:
    """
    Lists the files in a directory provided by the user.
    :param path: The path to a directory to list files from.
    :return: A list of files in the directory.
    """
    full_path = resolve_abs_path(path)
    all_files = []
    for item in full_path.iterdir():
        all_files.append({
            "filename": item.name,
            "type": "file" if item.is_file() else "dir",
        })
    return {
        "path": str(full_path),
        "files": all_files,
    }


def edit_file_tool(path: str, old_str: str, new_str: str) -> Dict[str, Any]:
    """
    Replaces first occurrence of old_str with new_str in file.
    If old_str is empty, create/overwrite file with new_str.
    :param path: The path to the file to edit.
    :param old_str: The string to replace.
    :param new_str: The string to replace with.
    :return: A dictionary with the path to the file and the action taken.
    """
    full_path = resolve_abs_path(path)
    if old_str == "":
        full_path.write_text(new_str, encoding="utf-8")
        return {
            "path": str(full_path),
            "action": "created_file",
        }

    original = full_path.read_text(encoding="utf-8")
    if original.find(old_str) == -1:
        return {
            "path": str(full_path),
            "action": "old_str not found",
        }

    edited = original.replace(old_str, new_str, 1)
    full_path.write_text(edited, encoding="utf-8")
    return {
        "path": str(full_path),
        "action": "edited",
    }


TOOL_REGISTRY = {
    "read_file": read_file_tool,
    "list_files": list_files_tool,
    "edit_file": edit_file_tool,
}

OPENAI_TOOLS = [
    {
        "type": "function",
        "name": "read_file",
        "description": "Gets the full content of a file provided by the user.",
        "parameters": {
            "type": "object",
            "properties": {
                "filename": {
                    "type": "string",
                    "description": "The name or path of the file to read.",
                },
            },
            "required": ["filename"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "list_files",
        "description": "Lists the files in a directory provided by the user.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The path to a directory to list files from.",
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": "edit_file",
        "description": "Replaces first occurrence of old_str with new_str in a file. If old_str is empty, create or overwrite the file with new_str.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "The path to the file to edit.",
                },
                "old_str": {
                    "type": "string",
                    "description": "The string to replace. Use an empty string to create or overwrite the file.",
                },
                "new_str": {
                    "type": "string",
                    "description": "The replacement string.",
                },
            },
            "required": ["path", "old_str", "new_str"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

SYSTEM_PROMPT = """
You are a coding assistant whose goal it is to help us solve coding tasks.
You have access to a series of tools you can execute.
"""


def get_full_system_prompt() -> str:
    return SYSTEM_PROMPT


def extract_tool_invocations(output: List[Any]) -> List[Tuple[str, Dict[str, Any], Any]]:
    """
    Return list of (tool_name, args, tool_call) requested by Responses API
    function_call output items.
    """
    invocations = []
    for op in output:
        if op.type != "function_call":
            continue

        try:
            invocations.append((op.name, json.loads(op.arguments), op))
        except Exception:
            print("*********** FAILED TO LOAD TOOL CALL *************")
            print(op)
            print("*********** FAILED TO LOAD TOOL CALL *************")

    return invocations


def execute_llm_call(system_content: str, input_messages: List[Any]):
    response = client.responses.create(
        model="gpt-5.5",
        instructions=system_content,
        input=input_messages,
        tools=OPENAI_TOOLS,
        max_output_tokens=2000,
    )
    return response.output, response


def execute_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    tool = TOOL_REGISTRY.get(name)
    if tool is None:
        return {
            "error": f"Unknown tool: {name}",
            "tool_name": name,
        }

    try:
        if name == "read_file":
            return tool(args.get("filename", "."))
        if name == "list_files":
            return tool(args.get("path", "."))
        if name == "edit_file":
            return tool(
                args.get("path", "."),
                args.get("old_str", ""),
                args.get("new_str", ""),
            )
    except Exception as exc:
        return {
            "error": "Tool execution failed",
            "tool_name": name,
            "exception_type": type(exc).__name__,
            "message": str(exc),
        }

    return {
        "error": f"Unhandled tool: {name}",
        "tool_name": name,
    }


def run_coding_agent_loop():
    system_content = get_full_system_prompt()

    print("*********** SYSTEM PROMPT *************")
    print(system_content)
    print("*********** SYSTEM PROMPT *************")

    conversation: List[Any] = []

    while True:
        try:
            user_input = input(f"{YOU_COLOR}You:{RESET_COLOR}:")
        except (KeyboardInterrupt, EOFError):
            break

        user_message = user_input.strip()
        conversation.append({
            "role": "user",
            "content": user_message,
        })

        while True:
            assistant_output, assistant_response = execute_llm_call(system_content, conversation)
            tool_invocations = extract_tool_invocations(assistant_output)

            if not tool_invocations:
                output_text = assistant_response.output_text
                print(f"{ASSISTANT_COLOR}Assistant:{RESET_COLOR}: {output_text}")
                conversation.extend(assistant_output)
                break

            conversation.extend(assistant_output)

            for name, args, tool_call in tool_invocations:
                print(f"[Executing Tool] {name} with args: {args}")
                resp = execute_tool(name, args)

                conversation.append({
                    "type": "function_call_output",
                    "call_id": tool_call.call_id,
                    "output": json.dumps(resp),
                })


if __name__ == "__main__":
    run_coding_agent_loop()

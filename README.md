# My Coding Agent

A first-iteration coding agent in one Python file.

The agent keeps a terminal conversation with an OpenAI model. Instead of using
native function calling, it teaches the model a small text protocol:

```text
tool: TOOL_NAME({"arg": "value"})
```

`main.py` parses those lines, runs the local tool, sends back a
`tool_result(...)` message, and repeats until the model answers normally.

## Requirements

- Python 3.10+
- An OpenAI API key

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root:

```bash
OPENAI_API_KEY=your_api_key_here
```

## Run

```bash
python main.py
```

Exit with `Ctrl-C` or EOF.

## Tools

The agent has three local tools:

- `read_file`
- `list_files`
- `edit_file`

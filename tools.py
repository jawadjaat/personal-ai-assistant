
import ast
import operator
import math
from datetime import datetime
from pathlib import Path
from ddgs import DDGS
from pypdf import PdfReader
from docx import Document

OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}


def calculate(expression):
    try:
        tree = ast.parse(expression, mode="eval")

        def evaluate(node):
            if isinstance(node, ast.Expression):
                return evaluate(node.body)

            if isinstance(node, ast.Constant):
                if type(node.value) in (int, float):
                    return node.value
                raise ValueError("Only numbers are allowed.")

            if isinstance(node, ast.UnaryOp):
                value = evaluate(node.operand)
                if isinstance(node.op, ast.UAdd):
                    return value
                if isinstance(node.op, ast.USub):
                    return -value

            if isinstance(node, ast.BinOp):
                left = evaluate(node.left)
                right = evaluate(node.right)
                operation = OPERATORS.get(type(node.op))

                if operation is None:
                    raise ValueError("Unsupported operation.")

                if isinstance(node.op, ast.Pow):
                    if abs(right) > 10 or abs(left) > 1000000:
                        raise ValueError("Power operation is too large.")

                result = operation(left, right)

                if isinstance(result, (int, float)) and not math.isfinite(result):
                    raise ValueError("Invalid result.")

                return result

            raise ValueError("Invalid mathematical expression.")

        return evaluate(tree)

    except ZeroDivisionError:
        return "Error: Cannot divide by zero."
    except Exception as error:
        return f"Calculator Error: {error}"


def get_current_datetime():
    return datetime.now().astimezone().strftime(
        "%A, %d %B %Y, %I:%M:%S %p %Z"
    )


def count_words(text):
    return {
        "words": len(text.split()),
        "characters": len(text),
        "characters_without_spaces": len(text.replace(" ", ""))
    }


def web_search(query):
    try:
        results = DDGS().text(query, max_results=5)

        if not results:
            return "No search results found."

        output = []

        for item in results:
            output.append(
                f"Title: {item.get('title', '')}\n"
                f"URL: {item.get('href', '')}\n"
                f"Description: {item.get('body', '')}"
            )

        return "\n\n".join(output)

    except Exception as error:
        return f"Search Error: {error}"


def read_file(file_path):
    try:
        path = Path(file_path).expanduser()

        if not path.is_file():
            return "Error: File not found."

        if path.stat().st_size > 10 * 1024 * 1024:
            return "Error: File exceeds the 10 MB limit."

        extension = path.suffix.lower()

        if extension == ".txt":
            content = path.read_text(encoding="utf-8")

        elif extension == ".pdf":
            reader = PdfReader(str(path))
            content = "\n".join(
                page.extract_text() or ""
                for page in reader.pages
            )

        elif extension == ".docx":
            document = Document(str(path))
            content = "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
            )

        else:
            return "Error: Only PDF, TXT and DOCX files are supported."

        if not content.strip():
            return "No readable text found in this file."

        return content[:20000]

    except Exception as error:
        return f"File Reading Error: {error}"


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Calculate mathematical expressions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string"}
                },
                "required": ["expression"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_datetime",
            "description": "Get current local date and time.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "count_words",
            "description": "Count words and characters in text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"}
                },
                "required": ["text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the internet for current information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read text from a local PDF, TXT or DOCX file. Use the exact file path supplied by the user.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"}
                },
                "required": ["file_path"]
            }
        }
    }
]


def execute_tool(name, arguments):
    if name == "calculate":
        return str(calculate(arguments.get("expression", "")))

    elif name == "get_current_datetime":
        return get_current_datetime()

    elif name == "count_words":
        return str(count_words(arguments.get("text", "")))

    elif name == "web_search":
        return web_search(arguments.get("query", ""))

    elif name == "read_file":
        return read_file(arguments.get("file_path", ""))

    return f"Error: Unknown tool '{name}'."


if __name__ == "__main__":
    print("AI Agent Tools Test")
    print("Calculator:", execute_tool("calculate", {"expression": "1250 * 8"}))
    print("Date:", execute_tool("get_current_datetime", {}))
    print("Word Counter:", execute_tool("count_words", {"text": "Hello AI Agent"}))
    print("Web Search:", execute_tool("web_search", {"query": "Latest AI news"}))
    print("File Reader: Ready")

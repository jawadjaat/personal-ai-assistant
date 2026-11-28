
import ast
import operator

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

                return operation(left, right)

            raise ValueError("Invalid mathematical expression.")

        result = evaluate(tree)

        if isinstance(result, float) and not abs(result) < float("inf"):
            raise ValueError("Invalid result.")

        return result

    except ZeroDivisionError:
        return "Error: Cannot divide by zero."

    except Exception as error:
        return f"Calculator Error: {error}"


if __name__ == "__main__":

    print("AI Agent Calculator Test")
    print("25 * 4 =", calculate("25 * 4"))
    print("500 / 5 =", calculate("500 / 5"))
    print("100 + 250 =", calculate("100 + 250"))

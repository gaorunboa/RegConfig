import ast

def str_to_python(val: str):
    """
    将字符串转换为Python对象（数字、列表、字典等）。
    如果转换失败，返回原字符串。
    """
    try:
        return ast.literal_eval(val)
    except (ValueError, SyntaxError):
        return val

def python_to_str(val):
    """将Python对象转换为字符串存储"""
    if isinstance(val, (list, tuple, dict, int, float, bool)):
        return str(val)
    return val
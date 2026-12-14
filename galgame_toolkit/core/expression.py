from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from ..common.errors import ConditionError

VARIABLE_PATTERN = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")
COMPARE_OPERATORS = {"==", "!=", ">=", "<=", ">", "<"}
CONTAINER_OPERATORS = {"in", "not_in"}
TYPE_OPERATORS = {"is_int", "is_float", "is_number", "is_string", "is_bool", "is_list", "is_dict"}
LOGIC_KEYWORDS = {"and", "or", "not", "true", "false", "null"}
COMPARE_KEYWORDS = {
    "in", "not_in", "contains", "not_contains", "starts_with", "ends_with",
    "matches", "not_matches", "trim_eq", "eq_ignore_case", "intersects",
    "intersects_all", "has_intersection", "between", "not_between", "is_int",
    "is_float", "is_number", "is_string", "is_bool", "is_list", "is_dict",
}
# 静态校验认可的条件比较符全集；compare() 运行时兜底未收录符号。
VALID_CONDITION_OPERATORS = (
    "==", "!=", ">=", "<=", ">", "<",
    "in", "not_in",
    "is_int", "is_float", "is_number", "is_string", "is_bool", "is_list", "is_dict",
    "between", "not_between", "contains", "not_contains",
    "starts_with", "ends_with", "matches", "not_matches",
    "trim_eq", "eq_ignore_case",
    "intersects", "has_intersection", "intersects_all",
    "length_eq", "length_gt", "length_lt",
)

TOKEN_PATTERN = re.compile(
    r"""
    \s*(?:
        (?P<number>-?\d+(?:\.\d+)?)
        |(?P<string>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
        |(?P<name>[A-Za-z_][A-Za-z0-9_]*)
        |(?P<op>>=|<=|==|!=|>|<|\+|-|\*|/|\(|\)|,)
    )
    """,
    re.VERBOSE,
)


def render_text(text: str, variables: dict[str, Any]) -> str:
    """把 {{变量名}} 替换为当前变量值。

    未定义变量保留为空字符串，避免剧情文本直接抛错。
    """

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return str(variables.get(key, ""))

    return VARIABLE_PATTERN.sub(replace, text)


def evaluate_condition(
    condition: dict[str, Any],
    variables: dict[str, Any],
    flags: set[str],
) -> bool:
    kind = condition.get("type")

    if kind == "flag":
        has_flag = condition["flag"] in flags
        return not has_flag if condition.get("negate", False) else has_flag

    if kind == "variable":
        actual = variables.get(condition["key"])
        operator = condition.get("operator", "==")
        target = condition.get("value")
        result = compare(actual, operator, target)
        return not result if condition.get("negate", False) else result

    if kind == "expression":
        expression = condition.get("expression")
        if not expression:
            raise ConditionError("expression 条件缺少 expression 字段")
        result = evaluate_expression(expression, variables, flags)
        return not result if condition.get("negate", False) else result

    if kind == "group":
        logic = condition.get("logic", "and")
        children = condition.get("conditions", [])
        return evaluate_group(children, variables, flags, logic)

    if kind == "exists":
        return condition["key"] in variables

    if kind == "empty":
        return is_empty(variables.get(condition["key"]))

    if kind == "not_empty":
        return not is_empty(variables.get(condition["key"]))

    raise ConditionError(f"未知条件类型: {kind}")


def evaluate_group(
    conditions: list[dict[str, Any]],
    variables: dict[str, Any],
    flags: set[str],
    logic: str = "and",
) -> bool:
    if logic not in {"and", "or", "not"}:
        raise ConditionError(f"未知条件组合: {logic}")

    if logic == "not":
        if len(conditions) != 1:
            raise ConditionError("not 条件组只能包含一个子条件")
        return not evaluate_condition(conditions[0], variables, flags)

    evaluator = all if logic == "and" else any
    return evaluator(evaluate_condition(item, variables, flags) for item in conditions)


@dataclass
class ExpressionClause:
    left: Any
    operator: str
    right: Any

    def evaluate(self) -> bool:
        return compare(self.left, self.operator, self.right)


def evaluate_expression(expression: str, variables: dict[str, Any], flags: set[str]) -> bool:
    """解析受限表达式；支持括号、and/or/not、算术与比较判断。"""

    tokens = tokenize_expression(expression)
    parser = ExpressionParser(tokens, variables, flags)
    result = parser.parse_condition()
    if not parser.at_end():
        raise ConditionError(f"条件表达式存在多余内容: {expression}")
    return bool(result)


def tokenize_expression(expression: str) -> list[str]:
    tokens: list[str] = []
    pos = 0
    while pos < len(expression):
        match = TOKEN_PATTERN.match(expression, pos)
        if not match:
            if expression[pos].isspace():
                pos += 1
                continue
            raise ConditionError(f"无法解析条件表达式: {expression}")
        pos = match.end()
        token = match.group(0).strip()
        if token:
            tokens.append(token)
    return tokens


class ExpressionParser:
    """递归下降解析器，只暴露白名单算术和比较语义。"""

    def __init__(self, tokens: list[str], variables: dict[str, Any], flags: set[str]):
        self.tokens = tokens
        self.pos = 0
        self.variables = variables
        self.flags = flags

    def at_end(self) -> bool:
        return self.pos >= len(self.tokens)

    def peek(self) -> str | None:
        return None if self.at_end() else self.tokens[self.pos]

    def consume(self) -> str:
        token = self.peek()
        if token is None:
            raise ConditionError("条件表达式不完整")
        self.pos += 1
        return token

    def parse_condition(self) -> bool:
        return self.parse_or()

    def parse_or(self) -> bool:
        left = self.parse_and()
        while self.peek() == "or":
            self.consume()
            right = self.parse_and()
            left = left or right
        return left

    def parse_and(self) -> bool:
        left = self.parse_not()
        while self.peek() == "and":
            self.consume()
            right = self.parse_not()
            left = left and right
        return left

    def parse_not(self) -> bool:
        if self.peek() == "not":
            self.consume()
            return not self.parse_not()
        return self.parse_comparison()

    def parse_comparison(self) -> bool:
        left = self.parse_arithmetic()
        op = self.peek()
        if op in COMPARE_OPERATORS:
            self.consume()
            right = self.parse_arithmetic()
            return compare(left, op, right)
        if op in {"between", "not_between", "intersects_all"}:
            self.consume()
            lower = self.parse_arithmetic()
            comma = self.consume()
            if comma != ",":
                raise ConditionError(f"{op} 需要逗号分隔的多个值")
            upper = self.parse_arithmetic()
            bounds = [lower, upper]
            return compare(left, op, bounds)
        if op in COMPARE_KEYWORDS:
            self.consume()
            right = self.parse_arithmetic()
            return compare(left, op, right)
        return bool(left)

    def parse_arithmetic(self) -> Any:
        left = self.parse_term()
        while self.peek() in {"+", "-"}:
            op = self.consume()
            right = self.parse_term()
            left = apply_arithmetic(left, op, right)
        return left

    def parse_term(self) -> Any:
        left = self.parse_factor()
        while self.peek() in {"*", "/"}:
            op = self.consume()
            right = self.parse_factor()
            left = apply_arithmetic(left, op, right)
        return left

    def parse_factor(self) -> Any:
        token = self.consume()
        if token == "(":
            value = self.parse_condition()
            closing = self.consume()
            if closing != ")":
                raise ConditionError("条件表达式括号不匹配")
            return value
        if token == "-":
            return -self.parse_factor()
        if token == ",":
            raise ConditionError("比较符两侧不能使用逗号分隔列表")
        return resolve_literal(token, self.variables, self.flags)


def apply_arithmetic(left: Any, op: str, right: Any) -> Any:
    if not isinstance(left, (int, float)) or isinstance(left, bool):
        raise ConditionError("算术运算左侧必须是数值")
    if not isinstance(right, (int, float)) or isinstance(right, bool):
        raise ConditionError("算术运算右侧必须是数值")
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "*":
        return left * right
    if right == 0:
        raise ConditionError("算术运算除数不能为 0")
    return left / right


def resolve_literal(token: str, variables: dict[str, Any], flags: set[str]) -> Any:
    token = token.strip()
    if token == "true":
        return True
    if token == "false":
        return False
    if token == "null":
        return None
    if token.startswith("{{") and token.endswith("}}"):
        key = token[2:-2].strip()
        return variables.get(key)
    if token.startswith('"') and token.endswith('"'):
        return token[1:-1].replace('\\"', '"')
    if token.startswith("'") and token.endswith("'"):
        return token[1:-1].replace("\\'", "'")

    if token in variables:
        return variables[token]
    if token in flags:
        return True

    if token.startswith("^") or token.endswith("$"):
        return token

    try:
        number = float(token)
        return int(number) if number.is_integer() else number
    except ValueError:
        pass

    return token


def compare(actual: Any, operator: str, target: Any) -> bool:
    if operator in COMPARE_OPERATORS:
        return _compare_ordered(actual, operator, target)
    if operator in CONTAINER_OPERATORS:
        result = _contains(actual, target)
        return result if operator == "in" else not result
    if operator in TYPE_OPERATORS:
        return _check_type(actual, operator)
    if operator == "between":
        return is_between(actual, target)
    if operator == "not_between":
        return not is_between(actual, target)
    if operator == "contains":
        return _contains(actual, target)
    if operator == "not_contains":
        return not _contains(actual, target)
    if operator == "starts_with":
        return isinstance(actual, str) and str(actual).startswith(str(target))
    if operator == "ends_with":
        return isinstance(actual, str) and str(actual).endswith(str(target))
    if operator == "matches":
        return _matches(actual, target)
    if operator == "not_matches":
        return not _matches(actual, target)
    if operator == "trim_eq":
        return str(actual).strip() == str(target).strip()
    if operator == "eq_ignore_case":
        return str(actual).lower() == str(target).lower()
    if operator in {"intersects", "has_intersection"}:
        return _intersects(actual, target)
    if operator == "intersects_all":
        return _contains_all(actual, target)
    if operator == "length_eq":
        return _safe_length(actual) == target
    if operator == "length_gt":
        return _safe_length(actual) > target
    if operator == "length_lt":
        return _safe_length(actual) < target
    raise ConditionError(f"未知比较符: {operator}")


def _compare_ordered(actual: Any, operator: str, target: Any) -> bool:
    if operator == "==":
        return actual == target
    if operator == "!=":
        return actual != target
    if actual is None or target is None:
        raise ConditionError("参与数值比较的变量不能为缺失值")
    if operator == ">=":
        return actual >= target
    if operator == "<=":
        return actual <= target
    if operator == ">":
        return actual > target
    return actual < target


def _contains(container: Any, item: Any) -> bool:
    if isinstance(container, (str, list, tuple, dict, set)):
        return item in container
    raise ConditionError("contains/in 条件只能用于字符串或集合")


def _matches(actual: Any, pattern: Any) -> bool:
    if not isinstance(actual, str) or not isinstance(pattern, str):
        raise ConditionError("matches 条件两侧必须是字符串")
    try:
        return re.search(pattern, actual) is not None
    except re.error as exc:
        raise ConditionError(f"非法正则表达式: {pattern}") from exc


def _intersects(container: Any, target: Any) -> bool:
    left = _as_collection(container)
    right = _as_collection(target)
    return bool(set(left).intersection(right))


def _contains_all(container: Any, target: Any) -> bool:
    left = set(_as_collection(container))
    right = _as_collection(target)
    return set(right).issubset(left)


def _as_collection(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, set):
        return list(value)
    if isinstance(value, dict):
        return list(value.keys())
    if isinstance(value, str):
        return [value]
    raise ConditionError("集合条件只能用于列表、元组、集合、字典或字符串")


def _check_type(value: Any, operator: str) -> bool:
    if operator == "is_int":
        return isinstance(value, int)
    if operator == "is_float":
        return isinstance(value, float)
    if operator == "is_number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if operator == "is_string":
        return isinstance(value, str)
    if operator == "is_bool":
        return isinstance(value, bool)
    if operator == "is_list":
        return isinstance(value, list)
    if operator == "is_dict":
        return isinstance(value, dict)
    return False


def is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, (str, list, tuple, dict, set)):
        return len(value) == 0
    return False


def is_between(value: Any, bounds: Any) -> bool:
    if isinstance(bounds, str):
        parts = bounds.split(",")
        if len(parts) != 2:
            raise ConditionError("between 表达式需要下界,上界")
        bounds = [resolve_literal(part.strip(), {}, set()) for part in parts]
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
        raise ConditionError("between 条件需要 [下界, 上界]")
    lower, upper = bounds
    if value is None or lower is None or upper is None:
        raise ConditionError("between 条件不能比较缺失值")
    return lower <= value <= upper


def _safe_length(value: Any) -> int:
    if isinstance(value, (str, list, tuple, dict, set)):
        return len(value)
    raise ConditionError("length 比较符只能用于字符串或集合")


def extract_variable_keys(condition: dict[str, Any]) -> set[str]:
    """静态提取条件中引用的变量名。"""

    kind = condition.get("type")
    keys: set[str] = set()

    if kind in {"variable", "exists", "empty", "not_empty"}:
        if condition.get("key"):
            keys.add(condition["key"])

    if kind == "expression":
        keys.update(extract_expression_keys(str(condition.get("expression", ""))))

    if kind == "group":
        for child in condition.get("conditions", []):
            keys.update(extract_variable_keys(child))

    return keys


def extract_expression_keys(expression: str) -> set[str]:
    keys: set[str] = set()
    for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", expression):
        if token not in LOGIC_KEYWORDS and token not in COMPARE_KEYWORDS:
            keys.add(token)
    return keys


def collect_condition_types(condition: dict[str, Any]) -> set[str]:
    types: set[str] = {str(condition.get("type"))}
    if condition.get("type") == "group":
        for child in condition.get("conditions", []):
            types.update(collect_condition_types(child))
    return types


def flatten_conditions(conditions: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """展开 group 条件，保留嵌套结构供静态校验使用。"""

    flat: list[dict[str, Any]] = []
    for condition in conditions:
        flat.append(condition)
        if condition.get("type") == "group":
            flat.extend(flatten_conditions(condition.get("conditions", [])))
    return flat

"""McCabe complexity: SO-4 (1, 3, 7) and one function per decision point in SPEC FR-1.4."""


# --- SO-4 -----------------------------------------------------------------


def one(x):
    return x


def three(x, items):
    if x:
        return 1
    for item in items:
        print(item)
    return 0


def seven(items, flag, limit):
    total = 0
    for item in items:
        if item and flag:
            total += 1
        elif item > limit:
            break
    while total > limit:
        total -= 1
    try:
        check(total)
    except ValueError:
        total = 0
    return total


# --- One decision point each (expected complexity in the name) ------------


def if_elif_else_3(x):
    if x > 1:
        pass
    elif x > 0:
        pass
    else:
        pass


def for_else_2(items):
    for item in items:
        pass
    else:
        pass


async def async_for_2(items):
    async for item in items:
        pass


def while_else_2(x):
    while x:
        x -= 1
    else:
        pass


def two_excepts_3(x):
    try:
        x()
    except ValueError:
        pass
    except (TypeError, KeyError):
        pass
    finally:
        pass


def except_star_2(x):
    try:
        x()
    except* ValueError:
        pass


def with_two_items_2(a, b):
    with a, b:
        pass


async def async_with_2(a):
    async with a:
        pass


def assert_2(x):
    assert x


def and_three_operands_3(a, b, c):
    return a and b and c


def and_or_3(a, b, c):
    return a and b or c


def comprehension_two_ifs_4(items):
    return [x for x in items if x if x > 1]


def comprehension_two_fors_3(rows):
    return [cell for row in rows for cell in row]


def comprehension_two_fors_one_if_4(rows):
    return {cell for row in rows for cell in row if cell}


def generator_expression_2(items):
    return sum(x for x in items)


def match_three_cases_4(command):
    match command:
        case "go":
            pass
        case "stop":
            pass
        case _:
            pass


def conditional_expression_2(x):
    return 1 if x else 0


def nested_conditional_expression_3(x, y):
    return 1 if x else (2 if y else 3)


def lambda_counts_for_its_function_2(items):
    return sorted(items, key=lambda item: item.a or item.b)


def outer_2(x):
    if x:
        pass

    def inner_3(y):
        if y:
            pass
        if not y:
            pass

    class Local:
        if x:
            pass

    return inner_3, Local

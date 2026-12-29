"""Exact current parent test selection and admission of original saved node IDs."""

PARENT_TEST_ROOT = "tests/integration/runtime/parent_input"
ORIGINAL_PARENT_SUITE = "tests/integration/runtime/test_parent_input.py"


def parent_case_node(name: str) -> str:
    """Select the defining test module without changing a case or parameter ID."""
    function = name.partition("[")[0]
    module = (
        "test_stock.py"
        if function == "test_parent_and_stock_gamepad_menu_exit_without_reflection"
        else "test_input.py"
    )
    return PARENT_TEST_ROOT + "/" + module + "::" + name


def retained_parent_case_name(nodeid: object) -> str:
    """Admit exact original or current saved locations, never a live selector alias."""
    if not isinstance(nodeid, str):
        return ""
    suite, separator, name = nodeid.rpartition("::")
    if separator and (
        suite == ORIGINAL_PARENT_SUITE or nodeid == parent_case_node(name)
    ):
        return name
    return ""

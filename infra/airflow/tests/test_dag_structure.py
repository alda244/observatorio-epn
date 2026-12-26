def test_every_task_scope_is_accepted_by_its_dag_parameters():
    """Una tarea que comprueba `_in_scope("x")` es inalcanzable si «x» no está en el enum."""
    import ast
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "dags/source_processing.py").read_text()
    tree = ast.parse(source)
    scopes = {
        node.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "_in_scope"
    }
    accepted = {
        element.value
        for node in ast.walk(tree)
        if isinstance(node, ast.keyword) and node.arg == "enum" and isinstance(node.value, ast.List)
        for element in node.value.elts
    }
    assert scopes and scopes <= accepted, sorted(scopes - accepted)

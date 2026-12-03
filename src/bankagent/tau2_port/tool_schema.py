# Ported from tau2-bench (https://github.com/sierra-research/tau2-bench),
# commit eb922f20204e3ed2e639699c87c6844f294d48e2, file src/tau2/environment/tool.py
# (itself adapted from https://github.com/BerriAI/appl/blob/main/appl/core/tool.py).
# Copyright (c) Sierra Research, MIT licence: see data/tau2_banking/LICENSE.
# Changes: kept only the schema building (Tool.parse_data and openai_schema) as a
# function; dropped the Tool class, return/raise/example parsing and serialisers.

import inspect
from typing import Any, Callable

from docstring_parser import parse
from pydantic import Field, create_model


def openai_schema(func: Callable) -> dict:
    """The function-calling schema tau2 sends to the model for one tool.

    Parameters come from the signature, their descriptions from the docstring's
    Args section; the description is the docstring's short and long description.
    """
    sig = inspect.signature(func)
    doc = parse(func.__doc__ or "")
    doc_param = {p.arg_name: p for p in doc.params}
    params: dict[str, Any] = {}
    for name, param in sig.parameters.items():
        anno = param.annotation
        default = ... if param.default is param.empty else param.default
        if name in doc_param:
            default = Field(default, description=doc_param[name].description)
            if anno is param.empty and doc_param[name].type_name is not None:
                anno = doc_param[name].type_name
        if anno is param.empty:
            anno = Any
        params[name] = (anno, default)

    short, long = doc.short_description or "", doc.long_description or ""
    description = short + "\n\n" + long if short and long else short or func.__name__
    return {
        "type": "function",
        "function": {
            "name": func.__name__,
            "description": description,
            "parameters": create_model("parameters", **params).model_json_schema(),
        },
    }

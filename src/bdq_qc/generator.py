"""Generate Python stubs from the TDWG TG2 test descriptor CSV."""

import argparse
import csv
import keyword
import re
from pathlib import Path

from jinja2 import Environment, StrictUndefined


TEMPLATE = """\
from typing import Annotated
from bdq_qc.ffdq import (ActedUpon, Consulted, Parameter, Registry,
                         DQResponse, ComplianceValue, validation, amendment, issue, measure)

registry = Registry()
{% for test in tests %}
@registry.register
@{{ test.kind }}(label={{ test.label|repr }}, guid={{ test.guid|repr }},
            version={{ test.version|repr }}, specification={{ test.specification|repr }})
def {{ test.name }}(
{% for arg in test.arguments %}    {{ arg.name }}: Annotated[str | None, {{ arg.kind }}({{ arg.term|repr }})] = None,
{% endfor %}) -> DQResponse{% if test.kind == 'validation' %}[ComplianceValue]{% endif %}:
    raise NotImplementedError({{ (test.label ~ ' is not implemented')|repr }})
{% endfor %}
"""

FIELDS = {
    "InformationElement:ActedUpon": "ActedUpon",
    "InformationElement:Consulted": "Consulted",
    "Parameters": "Parameter",
}
REQUIRED = {"Label", "Type", "term_localName", "iri", "ExpectedResponse", *FIELDS}


def _identifier(value):
    value = value.rsplit(":", 1)[-1]
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", value).lower()
    value = re.sub(r"\W", "_", value, flags=re.ASCII).strip("_")
    if not value:
        raise ValueError("Empty Python identifier")
    if value[0].isdigit() or keyword.iskeyword(value):
        value = "field_" + value
    return value


def generate(source, output):
    with open(source, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = REQUIRED - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")
        tests = []
        seen = set()
        for row in reader:
            label, kind = row["Label"].strip(), row["Type"].strip().lower()
            if not label or kind not in {"validation", "amendment", "issue", "measure"}:
                raise ValueError(f"Invalid label or type on CSV line {reader.line_num}")
            name = _identifier(label)
            if name in seen:
                raise ValueError(f"Duplicate Python test name: {name}")
            seen.add(name)
            args, names = [], set()
            for field, role in FIELDS.items():
                for term in row[field].split(","):
                    term = term.strip()
                    if not term:
                        continue
                    arg_name = _identifier(term)
                    if arg_name in names:
                        raise ValueError(f"Duplicate argument {arg_name} in {label}")
                    names.add(arg_name)
                    args.append({"name": arg_name, "term": term, "kind": role})
            tests.append({"name": name, "label": label, "kind": kind,
                          "guid": row["term_localName"].strip(),
                          "version": row["iri"].strip(),
                          "specification": row["ExpectedResponse"], "arguments": args})
    env = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
    env.filters["repr"] = repr
    rendered = env.from_string(TEMPLATE).render(tests=tests)
    compile(rendered, str(output), "exec")
    Path(output).write_text(rendered, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="TDWG test descriptor CSV")
    parser.add_argument("output", help="Python module to write")
    args = parser.parse_args()
    generate(args.source, args.output)


if __name__ == "__main__":
    main()

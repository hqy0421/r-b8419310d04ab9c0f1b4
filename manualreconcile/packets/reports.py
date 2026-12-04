"""Write an internal report or locally verified packet to a chosen destination."""

import csv
import json
from pathlib import Path
from tempfile import NamedTemporaryFile


def csv_value(value):
    if value is None:
        return ""
    if isinstance(value, str) and value.lstrip("\ufeff \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def save_rows(path, columns, records):
    target = Path(path)
    staged = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8-sig", newline="", dir=target.parent,
                                prefix=".manual-report-", suffix=".csv", delete=False) as stream:
            staged = Path(stream.name)
            writer = csv.writer(stream)
            writer.writerow(columns)
            for record in records:
                writer.writerow(tuple(map(csv_value, record)))
        staged.replace(target)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def save_document(path, document):
    target = Path(path)
    staged = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                prefix=".manual-packet-", suffix=".json", delete=False) as stream:
            staged = Path(stream.name)
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        staged.replace(target)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)

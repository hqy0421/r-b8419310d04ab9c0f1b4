"""Read the citation occurrences in a set of verified maintenance packets."""

from collections import defaultdict
from dataclasses import dataclass
import json

from . import verify
from .audit import MAX_PACKET


@dataclass(frozen=True)
class Occurrence:
    source: str
    publication: str
    edition: str
    page: int
    section: str
    paragraph: int
    slot: str
    snapshot: str
    operation: str
    file: str
    quote: str


def entries(results, snapshots, manuals):
    report = []
    errors = []
    for item in results:
        if not item.valid:
            continue
        try:
            with item.target.open("rb") as stream:
                content = stream.read(MAX_PACKET + 1)
            if len(content) > MAX_PACKET:
                raise ValueError("Packet exceeded the size limit after verification.")
            packet = json.loads(content)
            if packet.get("sha256") != item.digest or not verify(packet, snapshots, manuals)["valid"]:
                raise ValueError("Packet changed after verification. Run the file check again.")
        except (OSError, ValueError, AttributeError) as error:
            errors.append((item.target.name, str(error)))
            continue
        reference = packet["payload"]["review"]
        for unit in reference["units"]:
            for citation in unit["citations"]:
                report.append(Occurrence(
                    citation["id"], citation["publication"], citation["edition"],
                    citation["page"], citation["section"], citation["paragraph"],
                    unit["slot"], reference["snapshot"], reference["operation"], item.target.name, citation["quote"],
                ))
    report.sort(key=lambda row: (row.publication, row.edition, row.page, row.source,
                                 row.snapshot, row.operation, row.slot, row.file))
    return tuple(report), tuple(errors)


def occurrences(rows, *, query="", publication=None, edition=None):
    words = query.casefold().split()
    found = []
    for row in rows:
        if publication and row.publication != publication or edition and row.edition != edition:
            continue
        text = " ".join((row.source, row.publication, row.edition, row.section, str(row.page),
                         row.operation, row.slot, row.file, row.quote)).casefold()
        if all(word in text for word in words):
            found.append(row)
    return tuple(found)


def citations_summary(rows):
    publications = {(row.publication, row.edition) for row in rows}
    repeated = defaultdict(set)
    for row in rows:
        repeated[row.source].add(row.file)
    cross_files = sum(len(files) > 1 for files in repeated.values())
    return {"publications": len(publications), "citations": len(repeated), "rows": len(rows), "cross_files": cross_files}

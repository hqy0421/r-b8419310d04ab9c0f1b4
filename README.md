# ManualReconcile

ManualReconcile reconciles synthetic equipment manuals against a registered device snapshot. The service matches individual host and module identities, explains rejected passages, detects mutually exclusive instructions, and creates a packet whose citations can be verified independently.

## Run

Use Python 3.11 or later. The service and tests only use the standard library.

```sh
python -B -m manualreconcile --port 8080
python -B -m unittest discover -s tests -v
```

Supply `--data-dir PATH` to load another fixture directory containing `snapshots.json` and `manuals.json`. To replace the deterministic proposal adapter from Python, pass an object implementing `Proposer.propose(slot, operation, eligible)` to `manualreconcile.api.create_server`. Passages include source coordinates and exact quotations. The review decides applicability, conflicts and citation integrity against the loaded originals.

## Desktop desk and reports

Run `python -m manualreconcile --desktop` to open the local Tk workbench. Use Review to check a
snapshot and operation, Evidence to inspect every eligible and rejected passage, and Manuals to
find the exact cited line. The Packets tab verifies local JSON, lists all cited passages and links
back to their registered source. The catalog tools check incoming source JSON and compare it
with the loaded library. The Trial tab previews the effect of a proposed equipment fact without
changing the registered snapshot. Keep local review notes and collections using `--notes PATH`.

The same reports can be used from a terminal.

```sh
python -m manualreconcile report inventory --filter 'snapshot=mixed-rack'
python -m manualreconcile report readiness --filter 'state=needs_review'
python -m manualreconcile report intake manualreconcile/data/manuals.json
python -m manualreconcile report packet packet.json
```

Read-only HTTP reports are available under `/reports/` for inventory, options, operations,
edition coverage, source requirements, source lookup and evidence.

## HTTP walkthrough

| Method and path | Input and result |
| --- | --- |
| GET /snapshots | List registered physical components and their independent identities. |
| GET /operations | List known operations. |
| POST /evidence | Submit `snapshot` and `operation` to inspect each affected slot's passages and reasons. |
| POST /reviews | Submit the same pair for a supported or needs-review decision. |
| POST /packets | Submit the same pair to export verified citations. A review requiring attention returns 409 with its reasons. |
| POST /verify | Submit an exported packet verbatim. A failed verification returns 422. |

```sh
curl -fsS http://127.0.0.1:8080/snapshots
curl -fsS http://127.0.0.1:8080/evidence -H 'Content-Type: application/json' -d '{"snapshot":"mixed-rack","operation":"check-calibration"}'
curl -fsS http://127.0.0.1:8080/reviews -H 'Content-Type: application/json' -d '{"snapshot":"mixed-rack","operation":"align-dial"}'
curl -fsS http://127.0.0.1:8080/packets -H 'Content-Type: application/json' -d '{"snapshot":"mixed-rack","operation":"check-calibration"}' > packet.json
curl -fsS http://127.0.0.1:8080/verify -H 'Content-Type: application/json' --data-binary @packet.json
```

The calibration query should cite the early M-40 correction in the left slot and the newer M-40 passage on the right. Both modules share the marketed name Prism, as does a separate M-42 variant. The dial-alignment query encounters contradictory steps in the left slot. In `option-unknown`, select `fit-insert` to see how the review handles an unconfirmed option.

Packet hashes detect accidental changes. Verification also matches the snapshot, finds the exact original citations and recomputes the review, including applicability. The hash is a checksum and carries no signer identity. Packets can be checked after process restart against the same fixture data. All equipment and instructions are synthetic.

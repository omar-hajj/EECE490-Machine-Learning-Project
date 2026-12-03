# External confirmations still needed

Record a source, date and actual response before changing an item's status.
The existence of a configuration file is not evidence of approval.

| Item | Current evidence | Still needed |
| --- | --- | --- |
| Generator ratings | Historical peak outputs only | Usable kW ratings and derating per unit |
| Permitted parallel sets | Some observed combinations; parallel operation reported possible | Complete approved combinations/interlocks |
| Reserve/minimum run | Prototype 10% reserve, 3 hours | Operator-confirmed rules and switching restrictions |
| 1% acceptance limit | Proposed after September was opened | Operator agreement; it is not preregistered |
| Current workflow | Inferred from status records | Operator explanation of a representative day |
| Course constraint | Missing-input experiments exist; the team chose the constraint that every hour still gets a plan when meter data is missing | Not formally approved by the professor; stated as the team's own choice |
| Data publication | Private source ZIP kept out of Git | Authorized sharing route; no publication permission inferred |
| Contributions | Commit history and partial record | Each student supplies their actual contribution and defense |

Until these operational facts are confirmed and separately evaluated, Azm
outputs remain simulation only. Revising a threshold after seeing results
does not create a fresh safety test. New mitigation needs a frozen protocol
and genuinely new evaluation data.

The legacy `minimum_run_hours` setting implements a hold across short dips
to lower capacity. It is not a complete unit-by-unit minimum-on/off-time or
startup constraint. The UI now calls it **Hold short dips**. Historical scores
retain the original algorithm and parameter so their meaning stays traceable.

# Next readiness stage — December 4, 2026

Owner decisions: keep code license undecided; no approved source access exists. Prepare a permissions checklist. No live collection, public deployment, merge or release is authorized.

1. Integrate a hash-verified safetensors joint aspect extractor behind an explicit worker flag; preserve raw spans, unknowns and truncation; validate with synthetic tests and actual CPU smoke.
2. Extend prediction-blind annotation tooling to two independent annotation sets, validated adjudication, agreement and frozen accepted gold. Do not create human labels.
3. Supply development-only threshold/calibration selection and regression artifacts without re-tuning previously inspected test sets.
4. Run the Linux real-model workflow on the review branch, prepare and verify an aggregate-only deployment bundle and manual release commands; document the remaining owner-only gates.

Keep source providers disabled until permission evidence is supplied. Commit and push incremental changes to the existing upgrade branch, following the user's standing push authorization. All runtime quality results must be labeled synthetic, weak or human according to their actual provenance.

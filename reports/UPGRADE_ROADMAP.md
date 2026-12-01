# UPGRADE ROADMAP

**Branch:** `upgrade/quantum-compiler-next-generation`
**Status:** First typed-IR milestone implemented.

## Completed milestone

The first implementation slice adds:

- immutable typed IR model;
- KMX text compatibility adapter;
- adjacent-involution compiler pass;
- structural resource metrics;
- register metadata conflict validation;
- pass before/after resource and provenance fields.

## Next implementation slices

1. **Resource and validation hardening**
   - distinct register-ID counts;
   - direct opcode-specific condition/text validation;
   - non-string `Z_POW` exponent rejection.
2. **Native Kickmix adapter**
   - separate lowerer for the native extension;
   - KMB/KMX round-trip tests;
   - no official verifier invocation.
3. **Pass framework**
   - pass protocol scheduler;
   - provenance and before/after metrics;
   - deterministic pass order.
4. **Compiler CLI**
   - explicit input/output files;
   - canonical text output;
   - machine-readable resource report.
5. **DQI integration**
   - official register contract first;
   - reversible module construction;
   - bounded tests before official shots.
6. **DFTHC-SOS integration**
   - official sample provenance;
   - ANGLE constraints;
   - bounded structural tests before verifier approval.

## Explicit blockers

- DQI has no verified team-developed official circuit.
- DFTHC-SOS has no team-developed candidate.
- Native KMB/KMX lowering is deferred.
- Official verifier and benchmark acceptance are separate gates.

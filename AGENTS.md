# EVENTRA Repository Agent Instructions

## Craftsmanship & Architecture Mandate
- Follow the modular monolith architecture defined in `docs/SYSTEM_ARCHITECTURE.md`.
- Enforce strict TDD: RED (failing test) -> GREEN (minimal implementation) -> REFACTOR (clean design).
- Never bypass database transactions or row-level locks (`SELECT ... FOR UPDATE`) for booking, cancellation, or seat-addition flows.
- Use `Decimal` (`NUMERIC(10, 2)`) for all monetary values and timezone-aware UTC (`TIMESTAMPTZ`) for all timestamps.
- Keep business rules inside `services/` and persistence queries inside `repositories/`; routers handle only HTTP transport and schema mapping.
- Preserve exact TDD commit sequence in Git history; include AI co-author trailers on AI-assisted commits and store verified prompt logs in `prompts/` without fabrication.

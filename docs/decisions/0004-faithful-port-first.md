# 0004. Port behaviour as-is before improving it

- Status: Accepted
- Date: 2026-11-28

## Context
The frontend has many known bugs and security holes. Fixing them while moving code makes it impossible to tell whether a change in behaviour came from the move or from a fix.

## Decision
First move every server-side responsibility into the backend with the same behaviour, including known bugs. Success is: the backend runs on its own, the frontend talks to it, and everything that works today still works. Improvements come afterwards, one at a time, each with tests.

Exceptions, decided explicitly: authentication moves to Neon Auth (0003), and the frontend loses direct database access at the end of the port.

## Consequences
- Every deliberate difference from current behaviour is recorded in [../port/status.md](../port/status.md).
- Known ported bugs are listed there too, so they are fixed later rather than forgotten.

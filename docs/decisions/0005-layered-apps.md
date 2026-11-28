# 0005. Services, selectors, serializers, thin views

- Status: Accepted
- Date: 2026-11-28

## Context
The codebase must stay uniform and easy to extend as the port adds dozens of endpoints. Logic spread across views, serializers and models is hard to test and to find.

## Decision
Each domain app separates reads (selectors), writes and business rules (services), validation and output (serializers), HTTP (one `APIView` per endpoint), outbound HTTP (integrations) and errors (`ApplicationError` subclasses). The full rules are in [../architecture/backend-structure.md](../architecture/backend-structure.md).

## Consequences
- Business rules are tested directly at the service level, without HTTP.
- More files per feature, but each has one obvious home.
- Serializers do not save; `ModelSerializer.create/update` are not used.

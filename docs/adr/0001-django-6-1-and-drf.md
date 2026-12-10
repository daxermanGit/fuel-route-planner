---
status: accepted
date: 2026-12-10
---

# Django 6.1 and Django REST Framework on Python 3.14

## Context and Problem Statement

The assignment requires "the latest stable Django". On 2026-12-10 that is Django 6.1.4, which
requires Python 3.12 or newer. We need a web framework for a JSON API with input validation and a
small HTML map page.

## Considered Options

* Django 6.1 + Django REST Framework (DRF) 3.18
* Django 6.1 with plain `JsonResponse` views and hand-written validation
* Django 6.1 + django-ninja

## Decision Outcome

Chosen option: "Django 6.1 + DRF 3.18", because DRF serializers give declarative input validation
and consistent error payloads, it is the API layer recommended by *Two Scoops of Django*, and DRF
3.18 is the first release that supports Django 6.1 (older releases fail to import because Django 6.1
removed `cc_delim_re`). Python 3.14 is used because it is the newest interpreter supported by both.

### Consequences

* Good, because validation, status codes and error formats follow a well-known convention.
* Good, because the stack is current and officially supported end to end.
* Bad, because some helper libraries (django-environ 0.14, pytest-django 4.14) do not yet declare
  Django 6.1 in their metadata; we pin them and the test suite verifies they work.
* Neutral, OpenAPI generation (drf-spectacular) is left out: it has open issues with this exact
  version combination and is not required by the assignment.

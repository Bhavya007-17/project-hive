"""The digest that ties an approval to exactly the plan that a person saw."""

import hashlib

import rfc8785


def digest(plan):
    """SHA-256 over the plan without its digest, as canonical JSON (RFC 8785)."""
    return hashlib.sha256(rfc8785.dumps({k: v for k, v in plan.items() if k != "digest"})).hexdigest()

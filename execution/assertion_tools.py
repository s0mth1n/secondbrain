"""Shared assertion tool contract, with explicit vault/actor dispatch.

Importing this module does not resolve a vault, instantiate a host/server or
perform I/O. Schemas and validation are shared by MCP and native adapters.
"""
import copy

# Explicit reviewed assertion operations only. No automatic recall/extraction.
ASSERTION_OPS = {
    "assertion_subject": "subject", "assertion_put": "assert",
    "assertion_retract": "retract", "assertion_get": "get", "assertion_validate": "validate",
    "assertion_evidence": "evidence", "assertion_search": "search",
}
ASSERTION_TOOLS = []
for _name, _op in ASSERTION_OPS.items():
    _props = {"payload": {"type": "object"}, "request_id": {"type": "string"}, "actor": {"type": "string"}}
    _required = ["payload", "request_id"]
    if _op == "get":
        _props = {"subject_id": {"type": "string"}, "predicate": {"type": "string"},
                  "valid_at": {"type": "string"}, "limit": {"type": "integer"},
                  "max_bytes": {"type": "integer"}, "offset": {"type": "integer"}}
        _required = []
    elif _op == "search":
        _props = {"query": {"type": "string", "minLength": 1, "maxLength": 512},
                  "subject_id": {"type": "string"}, "predicate": {"type": "string"},
                  "valid_at": {"type": "string"},
                  "retraction": {"type": "string", "enum": ["all", "unretracted", "retracted"], "default": "all"},
                  "integrity": {"type": "string", "enum": ["all", "match", "needs_review"], "default": "all"},
                  "validity_filter": {"type": "string", "enum": ["all", "known_inside", "known_outside", "unknown"], "default": "all"},
                  "limit": {"type": "integer", "minimum": 1, "maximum": 200},
                  "max_bytes": {"type": "integer", "minimum": 1, "maximum": 131072},
                  "offset": {"type": "integer", "minimum": 0}}
        _required = ["query"]
    elif _op == "evidence":
        _props = {"source_path": {"type": "string", "description": "Exact curated brain Markdown path"},
                  "quote": {"type": "string", "minLength": 1, "maxLength": 8000},
                  "expected_revision": {"type": ["string", "null"], "pattern": "^[0-9a-f]{16}$",
                                        "description": "Optional revision from memory_read; refuses context drift even if quote unchanged"},
                  "start_char": {"type": "integer", "minimum": 0,
                                 "description": "Optional exact raw Unicode char offset, required for repeated quote"}}
        _required = ["source_path", "quote"]
    elif _op == "validate":
        _props = {}; _required = []
    if _op == "subject":
        _props["payload"] = {"type": "object", "properties": {"label": {"type": "string"}},
                             "required": ["label"], "additionalProperties": False}
    elif _op == "retract":
        _props["payload"] = {"type": "object", "properties": {"assertion_id": {"type": "string"}, "reason": {"type": "string"}},
                             "required": ["assertion_id", "reason"], "additionalProperties": False}
    elif _op == "assert":
        _props["payload"] = {"type": "object", "properties": {
            "subject_id": {"type": "string"}, "predicate": {"type": "string", "pattern": "^[a-z][a-z0-9_.-]{0,79}$"},
            "value": {"type": ["string", "boolean", "integer", "number"]}, "object_id": {"type": "string"},
            "source_path": {"type": "string"}, "source_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "quote": {"type": "string", "minLength": 1, "maxLength": 8000},
            "start_char": {"type": "integer", "minimum": 0}, "end_char": {"type": "integer", "minimum": 1},
            "claim_kind": {"type": "string", "enum": ["observation", "reported_claim", "plan"]},
            "scope": {"type": "string"}, "revalidates": {"type": "string"},
            "observed_at": {"type": ["string", "null"]}, "valid_from": {"type": ["string", "null"]}, "valid_to": {"type": ["string", "null"]}},
            "required": ["subject_id", "predicate", "source_path", "source_sha256", "quote", "start_char", "end_char", "claim_kind"],
            "oneOf": [{"required": ["value"], "not": {"required": ["object_id"]}},
                      {"required": ["object_id"], "not": {"required": ["value"]}}], "additionalProperties": False}
    ASSERTION_TOOLS.append({"name": _name,
        "description": ("Explicit lexical assertion discovery, not semantic search or automatic recall. Query all exact NFKC/casefold word tokens across subject label/predicate/value/object label/scope/quote. Ranks by matching field count then opaque ID; not confidence. Defaults include retracted/changed/unknown/historical claims with flags. Inspect source_integrity/retracted/validity. All filters explicit, validity_filter requires valid_at. Whole records paged, no clipping; may create store lock but no canonical write. " if _op == "search" else "") + "Explicit reviewed assertion " + _op + ". Evidence operation is read-only: selects caller quote, returns exact hash/offset object, never saves or infers claim; ambiguous quotes require offset. Use evidence before a separate reviewed put. Supply expected_revision from memory_read to refuse changed context even when quote still matches. Source quote matching is not truth, identity or entailment. No automatic recall. Put payload requires exact subject_id, predicate, value XOR object_id, source_path, source_sha256, quote/start_char/end_char and claim_kind; optional scope/observed_at/valid_from/valid_to/revalidates. Subject payload: label. Retract: assertion_id/reason. Use exact IDs returned by subject registration. Quotes become canonical private backup/Git content.",
        "inputSchema": {"type": "object", "properties": _props, "required": _required, "additionalProperties": False}})



def tool_schemas(prefix=""):
    result = copy.deepcopy(ASSERTION_TOOLS)
    for schema in result:
        schema["name"] = prefix + schema["name"]
    return result


def call(vault, name, arguments, default_actor):
    import assertions
    import store
    args = arguments or {}
    operation = ASSERTION_OPS[name]
    actor = args.get("actor") or default_actor
    if operation == "evidence":
        return assertions.evidence(vault, **args)
    if operation == "get":
        return assertions.query(vault, **args)
    if operation == "search":
        return assertions.search(vault, **args)
    if operation == "validate":
        with store.write_lock(vault):
            return {"valid": True, "events": len(assertions.load(vault)), "authenticity": "not_verified"}
    return assertions.write(vault, operation, args["payload"], args["request_id"], actor)


# Adapters convert the same bounded domain failures into their host error format.
DOMAIN_ERRORS = (ValueError, OSError, RuntimeError, TypeError, KeyError)

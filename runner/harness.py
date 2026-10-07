"""Fixed runtime protocol. No expected values or case definitions exist here."""

import importlib.util
import json
import sys

# Trusted startup acknowledgement precedes any candidate import. Docker dispatch is
# infrastructure time; module initialization belongs to the first two-second call.
print(json.dumps({"id": "ready"}), flush=True)
module = None
for line in sys.stdin:
    request = {}
    try:
        request = json.loads(line)
        if module is None:
            spec = importlib.util.spec_from_file_location("submission", "/job/submission.py")
            try:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
            except BaseException as exc:
                print(json.dumps({"id": "init", "error": type(exc).__name__}), flush=True)
                sys.exit(0)
        if request["function"] not in ("authenticate", "read_document", "get_note"):
            raise ValueError("Unknown callable")
        value = getattr(module, request["function"])(*request["args"])
        response = {"id": request["id"], "value": value}
        encoded = json.dumps(response, ensure_ascii=True, allow_nan=False)
        if len(encoded.encode()) > 65536:
            raise ValueError("Result too large")
    except BaseException as exc:
        encoded = json.dumps({"id": request.get("id"), "error": type(exc).__name__})
    print(encoded, flush=True)

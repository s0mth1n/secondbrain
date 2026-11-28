# Qualified symlink-loop target diagnostic

Resolving a qualified typed-edge target that is a symlink loop raises RuntimeError in pathlib on the supported Python runtime. The audit previously stopped with a traceback and no policy summary. That expected resolution failure now joins the existing target-not-found warning path, exit 1, so the remaining edges are audited too. Bare symlink-loop targets already produce the same policy warning through the regular-file inventory.

This catches RuntimeError only in the existing target-resolution block. It is not a general recovery handler: other OS errors still follow their previous paths. Regular symlink behavior, resolved containment, basename policy, source failures and check/use races remain unchanged. No write, repair or traversal of target contents is added.

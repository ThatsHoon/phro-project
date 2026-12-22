# A repeated mistake

A repeated mistake is placed by what enforces the fix, not by cost, since nothing fails when an agent skips prose. It counts once it has happened twice; a written rule broken again is that second time. Read the commits, reverts and corrections that show it, then take the first rung that holds:

| Rung | Fix |
|---|---|
| Architecture | One owner for the state, one supported way to do the task, the wrong path removed or hidden so it fails |
| Permission or hook | A `permissions.deny` entry, or a PreToolUse hook whose message names what to do instead |
| Type, lint or test | A check that fails on the mistake; prove it by running it on a real past instance |
| Written rule | Only for a judgment call no check can make, as one standing rule naming what it guards |

Name the rung in the rule that stays, mark it `(session: <why>; drop when: <fact>)` unless the user worded it, as compass's writing rules say, and report why each higher rung did not work. When a structural fix lands, the written rule it replaces is deleted on the user's yes: the rule was the symptom.

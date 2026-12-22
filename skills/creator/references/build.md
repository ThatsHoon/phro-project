# A script or hook with several steps or a side effect

A script or hook that runs several steps, or has a side effect such as a push, a deploy or a message, also gets:
- one JSON line per step start and end, under one run id, with the elapsed time and the error kind; no secrets or private paths in it;
- a log write that fails never stops the work;
- an error or refusal line names what is wrong, where, and the next step;
- a missing, ambiguous or unknown input stops the run before any side effect, never a guessed default;
- a step with a side effect runs once and is never retried by itself; retries follow a fixed list of error kinds;
- results go to a new folder each run, written as each step ends, never over an earlier run;
- in a hook or a stdio MCP server, logs go to stderr or a file, since stdout is what it returns.

A hook also follows `references/hooks.md` and an MCP server `references/mcp.md`, including their tests.

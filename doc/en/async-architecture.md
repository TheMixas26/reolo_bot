# Async conventions

- Await coroutine calls in async handlers and services. Do not use `asyncio.run()`
  from a running event loop.
- Keep blocking work out of the event loop. Use async clients and subprocesses;
  offload unavoidable synchronous CPU- or I/O-bound work with `asyncio.to_thread`.
- Create fire-and-forget plugin work with `core.tasks.create_background_task`.
  Give tasks a descriptive name and a standard logger. Their exceptions are
  logged, and outstanding tasks are cancelled before Telegram clients close.
- If a task is part of a feature's state, keep its handle and await it after
  cancellation. Cancellation should be allowed to propagate unless cleanup is
  required in a `finally` block.
- Prefer structured concurrency (`await`, `asyncio.gather`, or a task group)
  when the caller owns the work and needs its result.
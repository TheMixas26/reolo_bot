# Regression Log

Every production bug that matters should end up here and in a permanent automated test.

## Active regression cases already covered

1. `random` name shadowing must never break text selection again.
   Test: `tests/test_thx_for_message.py::ThxForMessageTests::test_random_modules_are_not_shadowed`

2. Missing or broken dialogue keys in `texts.json` must be caught before release.
   Test: `tests/test_dialogue_texts.py`

3. The acknowledgement flow for user submissions must keep routing the right response type.
   Test: `tests/test_submission_acknowledgement.py`

4. Async functions of the database layer must always be awaited. A missed `await`
   silently returns a coroutine instead of data, so the bot starts but commands break.
   Test: `tests/test_async_db_usage.py`

5. EventBus diagnostic history must evict old events and allow retention to be
   disabled without interrupting delivery to subscribers.
   Tests: `tests/test_event_bus.py::EventBusTests::test_default_history_evicts_the_oldest_event`
   and `tests/test_event_bus.py::EventBusTests::test_history_limit_does_not_limit_delivery`

## Rule for new bugs

1. Reproduce the bug in a failing test first.
2. Fix the code in a separate task.
3. Keep the regression test forever unless the feature is removed.

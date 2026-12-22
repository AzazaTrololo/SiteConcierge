from ragbot.chatlog import RETENTION_SECONDS, ChatLog


def test_sessions_become_due_when_idle_or_closed_and_again_after_new_messages():
    log = ChatLog(":memory:")
    log.record("idle", "en", "q", "a", "site", now=100)
    log.record("closed", "en", "q", "a", "site", now=900)
    log.record("active", "en", "q", "a", "site", now=900)
    log.close("closed")

    assert log.due(500, 20, now=910) == ["idle"]
    assert log.due(500, 20, now=1000) == ["idle", "closed"]

    log.mark_sent("closed", 900)
    assert log.due(500, 20, now=1000) == ["idle"]
    log.record("closed", "en", "q2", "a2", "site", now=1000)
    assert log.due(500, 20, now=1100) == ["idle"]
    assert log.due(500, 20, now=1600) == ["idle", "active", "closed"]


def test_mark_sent_is_ignored_if_a_message_arrived_meanwhile():
    log = ChatLog(":memory:")
    log.record("s", "en", "q", "a", "site", now=100)
    log.record("s", "en", "q2", "a", "site", now=200)
    log.mark_sent("s", 100)
    assert log.due(0, 0, now=300) == ["s"]


def test_stats_unanswered_and_period():
    log = ChatLog(":memory:")
    log.record("old", "en", "q", "a", "site", now=10)
    first = log.record("s", "ru", "сколько стоит?", "a", "unknown", now=100)
    log.record("s", "ru", "q", "a", "site", now=101)
    log.rate("s", first, "down")

    stats = log.stats(since=50)

    assert (stats.sessions, stats.questions, stats.unanswered, stats.up, stats.down) == (1, 2, 1, 0, 1)
    assert stats.languages == {"ru": 1}
    assert [e.question for e in log.unanswered()] == ["сколько стоит?"]


def test_data_and_settings_survive_a_restart_and_old_chats_are_purged(tmp_path):
    path = tmp_path / "chats.db"
    log = ChatLog(path)
    log.record("old", "en", "q", "a", "site", now=0)
    log.record("new", "en", "q", "a", "site", now=RETENTION_SECONDS)
    log.set("paused", "1")
    log.set("paused", "0")

    log = ChatLog(path)
    log.purge(now=RETENTION_SECONDS + 1)

    assert [s.id for s in log.latest()] == ["new"]
    assert log.stats(0).questions == 1
    assert log.get("paused") == "0"

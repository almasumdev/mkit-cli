from datetime import date

from mkit.cloud import insight


def test_crash_search_sends_a_utc_window_play_needs():
    # Without a window errorIssues:search answers with no issues at all
    # (Walkie: 0 issues without one, dozens with one).
    params = insight._interval(30, today=date(2026, 11, 3))
    assert params['interval.startTime.timeZone.id'] == 'UTC'
    assert params['interval.endTime.timeZone.id'] == 'UTC'
    assert (params['interval.startTime.year'], params['interval.startTime.month'], params['interval.startTime.day']) == (2026, 10, 4)
    assert (params['interval.endTime.year'], params['interval.endTime.month'], params['interval.endTime.day']) == (2026, 11, 3)

"""Phase 4 step 2: one deadline per browser try (docs/decisions.md,
"2026-12-20: browser path time limits (Phase 4 step 2)")."""

from packages.download_management.download_manager import browser_try_deadline


def test_no_partial_gives_up_90s_after_click():
    assert browser_try_deadline(1000.0, None) == 1090.0


def test_growth_extends_to_stall_limit():
    assert browser_try_deadline(1000.0, 1080.0) == 1110.0  # 80 s + 30 s stall


def test_early_growth_never_shortens_the_base_wait():
    assert browser_try_deadline(1000.0, 1005.0) == 1090.0


def test_growth_capped_at_transfer_limit():
    assert browser_try_deadline(1000.0, 1290.0) == 1300.0

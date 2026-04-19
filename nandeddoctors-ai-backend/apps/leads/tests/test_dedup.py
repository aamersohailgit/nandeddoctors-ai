from apps.leads.pipeline.dedup import is_same_doctor


def test_identical_names_same_locality_match():
    assert is_same_doctor("asha rao", "nanded city", "asha rao", "nanded city")


def test_title_variations_match():
    # normalized by caller, but test robustness on already-normalized input
    assert is_same_doctor("asha rao", "nanded city", "asha r rao", "nanded city")


def test_different_locality_blocks_match():
    assert not is_same_doctor("asha rao", "nanded city", "asha rao", "degloor")


def test_different_names_dont_match():
    assert not is_same_doctor("asha rao", "nanded city", "bhakti desai", "nanded city")


def test_typo_close_match():
    # "ashaa" vs "asha" should still match at 90+ similarity
    assert is_same_doctor("ashaa rao", "nanded city", "asha rao", "nanded city")

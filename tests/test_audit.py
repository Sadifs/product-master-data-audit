import pandas as pd

from pmda.audit import anonymize_creators, is_source_account


def test_organizations_imports_and_apps_keep_their_names():
    for name in ["org-eu-ecolabel-test", "smoothie-app", "prepperapp", "kiliweb", "openfoodfacts-contributors"]:
        assert is_source_account(name)


def test_individual_usernames_are_replaced_and_numbered_by_record_count():
    creators = pd.Series(["alice99", "org-x", "bob", "bob", "bob", "alice99", "alice99", "alice99"])
    out = anonymize_creators(creators)
    assert "alice99" not in set(out) and "bob" not in set(out)
    assert out[0] == "Individual contributor 1"      # alice99 has the most records
    assert out[2] == "Individual contributor 2"
    assert out[1] == "org-x"

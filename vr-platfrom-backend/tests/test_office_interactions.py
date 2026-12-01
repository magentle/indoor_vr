from app.services.demo_furniture import _catalogue, demo_units, shell_payload
from app.services.office_interactions import retired_office_locator


def test_office_groups_are_disjoint_and_preserve_source():
    raw = _catalogue()["Office"]["items"]
    before = repr(raw)
    groups = demo_units("Office")
    assert len(groups) == 8
    assert repr(raw) == before
    paths = [u["prefab"] for u in groups]
    for unit in groups:
        paths.extend(p["prefab"] for p in unit.get("parts", []))
    assert len(paths) == len(set(paths))
    assert len(shell_payload("Office")["locators"]) == len(paths)
    for root in groups:
        original = next(u for u in raw if u["prefab"] == root["prefab"])
        assert root["pos"] == original["pos"]
        assert root["rot"] == original["rot"]
        assert not retired_office_locator(root["prefab"])


def test_fixed_fittings_stay_baked_and_drawers_follow_desk():
    payload = shell_payload("Office")
    for path in ["0.1.0", "0.1.16", "0.1.63", "0.1.105", "0.2.1", "0.2.2", "0.2.3"]:
        locator = f"demopart:Office:{path}"
        assert locator not in payload["locators"]
        assert retired_office_locator(locator)
    desk_parts = payload["parts"]["demopart:Office:0.1.94"]
    for index in range(95, 101):
        assert f"demopart:Office:0.1.{index}" in desk_parts
    assert "demopart:Office:0.2.4" in desk_parts
    assert not retired_office_locator("catalogue-chair")
    assert not retired_office_locator("demopart:Bedroom_girl:0.1.5")


def test_office_support_ownership_does_not_move_floor_boxes_with_desk():
    payload = shell_payload("Office")
    for index in [49, 50, 92]:
        assert f"demopart:Office:0.1.{index}" not in payload["locators"]
    assert "demopart:Office:0.1.72" in payload["parts"]["demopart:Office:0.1.94"]
    assert "demopart:Office:0.1.72" not in payload["parts"]["demopart:Office:0.1.35"]
